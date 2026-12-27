/*
 * Coordinate CarPlay activation, cluster transport and steering wheel input.
 *
 * Start the sender in monitor mode. Require fresh H.264 access units before
 * detaching native navigation. The sender acknowledges the requested UDP
 * source port with bound=<port>; ready=1 separately confirms that it finished
 * writing a complete IDR on that binding.
 *
 * Stop the wheel watcher and reap the socket owner before restoring the
 * native route. Retain the journal until MS-S confirms encoder activation,
 * including when recovery resumes after a supervisor restart.
 */
#define _GNU_SOURCE
#include "settings.h"
#include "handover.h"
#include "log.h"
#include <pwd.h>
#include <signal.h>
#include <stdarg.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <time.h>

#define STATE CP_RUN "/sender.state"
#define CONTROL CP_RUN "/sender.ctl"
#define READY CP_RUN "/ready"
/* The installer labels /run/hmiplus for the HMI and it already reads status
 * there. Mirror the marker so availability does not depend on the label that
 * systemd gives RuntimeDirectory. */
#ifndef HMI_READY
#define HMI_READY "/run/hmiplus/carplay-ready"
#endif
#define PARKED CP_RUN ".parked"  /* survives systemd RuntimeDirectory cleanup */
#define SENDER "./carplay-sender"
#define GUARD "/tmp/moi3-aa-cluster/guard.status"
#define TAKEOVER_MS 9000
#define LOG_MAX (256 * 1024)

int wheel_main(void);
static volatile sig_atomic_t stopping;
static pid_t sender, wheel, receiver;
static struct endpoint destination;
static char port_text[12];
static int source_port, active;
static long input_since, input_progress, progress, retry_at;
static unsigned long last_au, last_out;

static void stop(int sig) { (void)sig; stopping = 1; }
static long now(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

void note(const char *format, ...)
{
    static char last[256];
    static unsigned repeated;
    char text[256];
    va_list args;
    va_start(args, format);
    vsnprintf(text, sizeof(text), format, args);
    va_end(args);
    if (!strcmp(text, last)) { ++repeated; return; }
    if (repeated) fprintf(stderr, "[%ld.%ld] (last line repeated %u times)\n", now() / 1000, now() / 100 % 10, repeated);
    repeated = 0;
    strcpy(last, text);
    fprintf(stderr, "[%ld.%ld] %s\n", now() / 1000, now() / 100 % 10, text);
}

static void log_open(void)
{
    int fd = open(CP_LOG, O_WRONLY | O_CREAT | O_APPEND | O_NOFOLLOW | O_CLOEXEC, 0644);
    if (fd < 0) return;
    (void)!dup2(fd, STDERR_FILENO);
    close(fd);
}

/* /run is memory. Keep the first part of this boot and the most recent one.
 * All writers append, so truncating the shared file is safe. */
static void log_trim(void)
{
    struct stat st;
    if (fstat(STDERR_FILENO, &st) || !S_ISREG(st.st_mode) || st.st_size < LOG_MAX) return;
    if (access(CP_LOG_FIRST, F_OK)) {
        static char data[LOG_MAX];
        int fd = open(CP_LOG, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
        ssize_t n = fd < 0 ? -1 : read(fd, data, sizeof(data));
        if (fd >= 0) close(fd);
        if (n > 0) (void)publish(CP_LOG_FIRST, data, n);
    }
    (void)!ftruncate(STDERR_FILENO, 0);
}

static pid_t spawn(char *const argv[], int output)
{
    pid_t parent = getpid(), pid = fork();
    if (pid) return pid;
    signal(SIGTERM, SIG_DFL);
    signal(SIGINT, SIG_DFL);
    if (prctl(PR_SET_PDEATHSIG, SIGTERM) || getppid() != parent) _exit(1);
    if (!argv) _exit(wheel_main());
    if (output >= 0 && dup2(output, STDOUT_FILENO) < 0) _exit(1);
    execvp(argv[0], argv);
    _exit(127);
}

static void terminate(pid_t *pid)
{
    if (*pid > 0) {
        kill(*pid, SIGTERM);
        for (int i = 0; i < 20; ++i) {
            if (waitpid(*pid, NULL, WNOHANG) == *pid) { *pid = 0; return; }
            usleep(25000);
        }
        kill(*pid, SIGKILL);
        while (waitpid(*pid, NULL, 0) < 0 && errno == EINTR) {}
    }
    *pid = 0;
}

/* Only fixed, bounded child outputs: the factory PID or one timing sample. */
static int run(char *const argv[], char *reply, size_t size, int timeout_ms)
{
    int p[2], status;
    if (pipe2(p, O_CLOEXEC)) return -1;
    pid_t pid = spawn(argv, p[1]);
    close(p[1]);
    long until = now() + timeout_ms;
    int ok = 0;
    while (pid > 0 && now() < until) {
        if (waitpid(pid, &status, WNOHANG) == pid) {
            ok = WIFEXITED(status) && !WEXITSTATUS(status);
            pid = 0;
            break;
        }
        usleep(25000);
    }
    terminate(&pid);
    if (ok && reply) {
        ssize_t n = read(p[0], reply, size - 1);
        if (n <= 0) ok = 0;
        else reply[n] = 0;
    }
    close(p[0]);
    return ok ? 0 : -1;
}

static int smack(const char *label, const char *path)
{
    return access("/smack/load2", F_OK) ? 0 :
        run((char *[]){"chsmack", "-a", (char *)label, (char *)path, NULL}, NULL, 0, 2000);
}

static void withdraw(void) { unlink(HMI_READY); unlink(READY); }

/* Only READY is required. A failed mirror merely hides the CarPlay choice. */
static int announce(void)
{
    if (publish(READY, "1\n", 2)) return -1;
    if (smack("hmi::app", READY)) note("ready marker label failed");
    if (publish(HMI_READY, "1\n", 2) || smack("hmi::app", HMI_READY))
        note("HMI marker failed");
    return 0;
}

static int restore(void)
{
    char text[16];
    int rc = read_text(PARKED, text, sizeof(text));
    if (rc) return rc == 1 ? 0 : -1;
    int port;
    if (sscanf(text, "%5d", &port) != 1 || port < 1 || port > 65535) return -1;
    if (!cluster_port_free(port) && cluster_port() != port) return -1;
    if (cluster_restore()) return -1;
    return unlink(PARKED);
}

static int release(void)
{
    unlink(CP_DISPLAY);
    terminate(&wheel);
    /* Reap the actual socket owner before touching native rendering. */
    terminate(&sender);
    if (receiver) unlink(MIB3_HELP_SOCK_DEFAULT);
    unlink(STATE);
    unlink(CONTROL);
    source_port = active = 0;
    last_au = last_out = input_since = input_progress = 0;
    return restore();
}

static int monitor(void)
{
    if (cluster_endpoint(&destination)) return -1;
    snprintf(port_text, sizeof(port_text), "%d", destination.port);
    unlink(MIB3_HELP_SOCK_DEFAULT);
    sender = spawn((char *[]){ SENDER, "--monitor", "--dst", destination.dst, "--port", port_text,
                  "--in", "unix:" MIB3_HELP_SOCK_DEFAULT, "--conn-state", STATE, "--ctl", CONTROL, NULL }, -1);
    if (sender <= 0) return -1;
    struct stat st;
    for (int i = 0; i < 40 && lstat(MIB3_HELP_SOCK_DEFAULT, &st); ++i) usleep(25000);
    struct passwd *account = getpwnam("sint_sec_carplay_display");
    if (!account || lstat(MIB3_HELP_SOCK_DEFAULT, &st) || !S_ISSOCK(st.st_mode) ||
        chmod(MIB3_HELP_SOCK_DEFAULT, 0600) || lchown(MIB3_HELP_SOCK_DEFAULT, account->pw_uid, -1)) return -1;
    if (smack("carplay::app", MIB3_HELP_SOCK_DEFAULT)) return -1;
    note("sender %d waits for video, cluster %s port %s", (int)sender, destination.dst, port_text);
    return 0;
}

static int enable(void)
{
    char reply[64];
    if (!receiver || kill(receiver, 0)) {
        int pid;
        if (run((char *[]){"python", "-B", "./activate.py", NULL}, reply, sizeof(reply), 15000) ||
            sscanf(reply, "%d", &pid) != 1 || pid <= 1) {
            note("receiver not active");
            return -1;
        }
        receiver = pid;
        note("receiver active in CarPlay process %d", pid);
    }
    if (!monitor()) return 0;
    note("sender or its socket not available");
    return -1;
}

static int change_area(int area)
{
    struct sockaddr_un address = { .sun_family = AF_UNIX, .sun_path = ZOOM_SOCKET };
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0) return -1;
    char command[] = { 'v', '0' + area, '\n' };
    int ok = !connect(fd, (struct sockaddr *)&address, sizeof(address)) &&
             send(fd, command, sizeof(command), MSG_NOSIGNAL) == sizeof(command);
    close(fd);
    return ok ? 0 : -1;
}

struct stream { int connected, ready, bound; unsigned long au, out; long stamp; };
static int stream_state(struct stream *s)
{
    char text[256];
    return !read_text(STATE, text, sizeof(text)) &&
           sscanf(text, "conn=%d ready=%d bound=%d au=%lu out=%lu ms=%ld", &s->connected, &s->ready,
                  &s->bound, &s->au, &s->out, &s->stamp) == 6 && s->connected;
}

static int aa_busy(void)
{
    char status[768];
    if (read_text(GUARD, status, sizeof(status))) return 0;
    char *stamp = strstr(status, "uptime=");
    return stamp && now()/1000 - atol(stamp + 7) < 6 && strstr(status, "cluster_routed=1");
}

/* The probe can finish before the next 200 ms sender publication. Accept
 * the same AU only within the existing freshness window, never indefinitely. */
static int fresh_input(const struct stream *s, long t)
{
    return s->au && s->au >= last_au && !s->bound && s->stamp <= t && t - s->stamp <= 600 &&
           (s->au > last_au || t - input_progress <= 600);
}

static int journal(int port)
{
    struct selection wanted;
    struct stream s;
    if (stopping || selection(&wanted) || wanted.cluster != CARPLAY || aa_busy() ||
        port != cluster_port() || !stream_state(&s) || !fresh_input(&s, now())) return -1;
    /* A timed-out RSI POST may still apply. Record the port before detaching. */
    char text[16];
    int n = snprintf(text, sizeof(text), "%d\n", port);
    last_au = s.au;
    last_out = s.out;
    return publish(PARKED, text, n);
}

/* A free port is only permission to try. The sender reports bound=<port>
 * after bind/connect; ready and the first complete IDR remain a separate gate. */
static int bind_port(int port, const char *cmd, int len, long started)
{
    long deadline = now() + 2000;
    if (deadline > started + TAKEOVER_MS) deadline = started + TAKEOVER_MS;
    long requested = 0, retry_after = 0;
    while (!stopping && now() < deadline) {
        struct selection wanted;
        struct stream s;
        if (selection(&wanted) || wanted.cluster != CARPLAY || aa_busy() || !stream_state(&s)) break;
        long t = now();
        if (t >= deadline) break;
        if (requested) {
            if (s.bound == port && s.stamp >= requested && s.stamp <= t) {
                source_port = port;
                input_progress = t;
                progress = started;
                note("sender uses port %d after %ld ms", port, t - started);
                return 0;
            }
            if (s.bound || t - requested >= 800) {
                /* ctl_poll deduplicates identical commands. Leave unbind in
                 * place through a sender publication before reusing the seed. */
                if (publish(CONTROL, "unbind", 6)) return -1;
                requested = 0;
                retry_after = t + 200;
            }
        } else if (!s.bound && s.stamp >= retry_after && cluster_port_free(port)) {
            if (publish(CONTROL, cmd, len)) return -1;
            requested = t;
        }
        usleep(50000);
    }
    if (requested) (void)publish(CONTROL, "unbind", 6);
    note("port %d not taken over, %s", port, cluster_port_free(port) ? "sender did not confirm" : "still in use");
    return -1;
}

static int takeover(void)
{
    long started = now();
    int port = cluster_port();
    if (port <= 0 || aa_busy()) {
        note(port <= 0 ? "video arrives, but the native map has no single source port" : "Android Auto uses the cluster");
        return 0;
    }
    note("video arrives, taking over port %d", port);
    char reply[96], cmd[128];
    int len = snprintf(cmd, sizeof(cmd), "bind %d", port);
    unsigned seq;
    unsigned long clock, stamp;
    if (!run((char *[]){ SENDER, "--probe", "--probe-video-only", "--dst", destination.dst,
              "--port", port_text, "--probe-secs", "1", "--probe-count", "8", "--seed", NULL },
              reply, sizeof(reply), 2200) && sscanf(reply, "%u %lu %lu", &seq, &clock, &stamp) == 3 &&
              seq <= 65535 && clock <= 0x1ffffffffUL && stamp <= (unsigned long)now())
        len += snprintf(cmd + len, sizeof(cmd) - len, " %u %lu %lu", seq, clock, stamp);
    if (cluster_park(port, journal)) return -1;
    return bind_port(port, cmd, len, started);
}

/* A stalled encoder is different from a quiet phone. Charge output stalls
 * only while input advances; don't bill the first resumed frame for the gap. */
static int watch_stream(const struct stream *s, long t)
{
    int advancing = s && s->au > last_au;
    if (advancing) {
        if (active && t - input_progress >= 1000) progress = t;
        last_au = s->au;
        input_progress = t;
    }
    if (s && s->ready && s->bound == source_port && s->out > last_out) {
        last_out = s->out;
        if (!active) note("CarPlay map runs in the cluster");
        active = 1;
        progress = t;
    }
    const char *why = t - input_progress >= 4500 ? "no more video from the phone" :
                      !active && t - progress >= TAKEOVER_MS ? "no keyframe sent in time" :
                      active && advancing && t - progress >= 3000 ? "sender stalled" : NULL;
    if (why) note("%s", why);
    return why ? -1 : 0;
}

static int supervise(void)
{
    static struct cp_display advertised;
    static int pending_area = -1;
    struct cp_display next;
    if (display_settings(&next)) {
        note("display settings not readable");
        return -1;
    }
    if (sender > 0 && waitpid(sender, NULL, WNOHANG) == sender) {
        sender = 0;
        note("sender ended");
        return -1;
    }
    if (sender > 0 && kill(receiver, 0)) {
        note("CarPlay process ended");
        return -1;
    }
    if (!sender) {
        if (enable()) return -1;
        pending_area = -1;
    } else if (advertised.area != next.area) {
        /* Custom geometry and scene are negotiated only on reconnect. */
        pending_area = next.area == CP_CUSTOM ? -1 : next.area;
    }
    if (access(CP_DISPLAY, F_OK) || memcmp(&advertised, &next, sizeof(next))) {
        if (publish(CP_DISPLAY, &next, sizeof(next))) return -1;
        advertised = next;
    }
    struct stream s;
    long t = now();
    if (!stream_state(&s)) {
        input_since = 0;
        return source_port ? watch_stream(NULL, t) : 0;
    }
    if (pending_area >= 0 && !change_area(pending_area)) pending_area = -1;
    if (!source_port) {
        if (!s.au || s.au == last_au) {
            if (t - input_progress > 600) input_since = 0;
            return 0;
        }
        input_progress = t;
        last_au = s.au;
        if (!input_since) input_since = t;
        if (t - input_since < 400 || t < retry_at) return 0;
        retry_at = t + 2000;
        return takeover();
    }
    if (watch_stream(&s, t)) return -1;
    if (active && (wheel <= 0 || waitpid(wheel, NULL, WNOHANG) != 0)) wheel = spawn(NULL, -1);
    return 0;
}

int main(int argc, char **argv)
{
    signal(SIGTERM, stop);
    signal(SIGINT, stop);
    log_open();
    note("supervisor start%s", argc == 2 ? " for clean-up" : "");
    withdraw();
    if (argc == 2 && !strcmp(argv[1], "--restore")) return release() != 0;
    if (argc != 1 || release() || announce()) return 1;
    enum provider chosen = NATIVE;
    while (!stopping) {
        log_trim();
        if (!sender && restore()) { sleep(2); continue; }
        struct selection wanted;
        struct stat st;
        if (lstat(CP_SETTINGS, &st) || !S_ISDIR(st.st_mode) || selection(&wanted)) {
            if (sender || !access(PARKED, F_OK)) release();
            usleep(500000);
            continue;
        }
        if (wanted.cluster != chosen) note("cluster map source: %s", names[chosen = wanted.cluster]);
        if (wanted.cluster != CARPLAY) {
            if (sender) {
                /* Handback may take seconds. Re-read the selection before
                 * giving AA the cluster, even on a successful release. */
                if (release()) sleep(2);
                continue;
            }
            project(wanted);
            usleep(500000);
            continue;
        }
        if (project(wanted) || supervise()) {
            release();
            sleep(2);
            continue;
        }
        usleep(200000);
    }
    withdraw();
    return release() != 0;
}
