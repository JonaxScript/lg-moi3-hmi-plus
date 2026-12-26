/* Simulation only. qemu-user does not implement IPV6_MULTICAST_IF and answers ENOPROTOOPT.
 * Accept that one option. The sender also uses SO_BINDTODEVICE, which works and selects eth0.3. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <netinet/in.h>
#include <sys/socket.h>

int setsockopt(int fd, int level, int name, const void *value, socklen_t size)
{
    int (*real)(int, int, int, const void *, socklen_t) = (int (*)(int, int, int, const void *, socklen_t))dlsym(RTLD_NEXT, "setsockopt");
    int result = real(fd, level, name, value, size);
    return result && errno == ENOPROTOOPT && level == IPPROTO_IPV6 && name == IPV6_MULTICAST_IF ? 0 : result;
}
