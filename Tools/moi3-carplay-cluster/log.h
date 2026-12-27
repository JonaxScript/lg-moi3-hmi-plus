#ifndef HMI_CARPLAY_LOG_H
#define HMI_CARPLAY_LOG_H

/* The head unit keeps no journal (Storage=none) and services write to
 * /dev/null. The supervisor therefore sends its stderr, which its helpers
 * inherit, to CP_LOG. The diagnostics export copies both files. */
#define CP_LOG CP_RUN ".log"
#define CP_LOG_FIRST CP_LOG ".first"

/* Append one line with the uptime. Repeats of the last line are only counted. */
void note(const char *format, ...) __attribute__((format(printf, 1, 2)));

#endif
