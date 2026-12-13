// macOS lifecycle helper. Supervise exactly one spawned process group, even if Qt crashes.
#include <errno.h>
#include <signal.h>
#include <spawn.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t stopping;

static void request_stop(int signo) {
    (void)signo;
    stopping = 1;
}

int main(int argc, char **argv, char **envp) {
    if (argc < 3 || argv[2][0] != '/') return 64;
    long parent = strtol(argv[1], NULL, 10);
    if (parent <= 1 || parent != getppid()) return 65;
    signal(SIGINT, request_stop);
    signal(SIGTERM, request_stop);
    signal(SIGHUP, request_stop);

    posix_spawnattr_t attributes;
    if (posix_spawnattr_init(&attributes) ||
        posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP) ||
        posix_spawnattr_setpgroup(&attributes, 0)) return 70;
    pid_t child;
    int error = posix_spawn(&child, argv[2], NULL, &attributes, argv + 2, envp);
    posix_spawnattr_destroy(&attributes);
    if (error) return 71;

    int grace = 0;
    for (;;) {
        int status;
        pid_t done = waitpid(child, &status, WNOHANG);
        if (done == child) {
            // A helper may exit before its descendants (including after SIGTERM).
            // The process group belongs exclusively to this invocation.
            kill(-child, SIGKILL);
            return WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
        }
        if (done == -1 && errno != EINTR) return 72;
        if (stopping || getppid() != parent) {
            if (grace == 0) kill(-child, SIGTERM);
            if (grace == 30) kill(-child, SIGKILL);
            ++grace;
        }
        usleep(100000);
    }
}
