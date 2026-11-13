#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <sched.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/statfs.h>
#include <sys/types.h>
#include <unistd.h>

#ifdef NDEBUG
#error "Build this regression with assertions enabled"
#endif

int mediguard_nsenter_main(int argc, char **argv);
int __real_open(const char *path, int flags, ...);
int __real_close(int fd);

static int metadata_fd = -1, migration_fd = -1;
static int namespace_fd = -1, namespace_closed, namespace_calls;
static int metadata_closed, migration_closed, stdin_flags;
static const char metadata_path[] = "/tmp/mediguard-cgroup-metadata";
static const char migration_path[] = "/tmp/mediguard-cgroup-output";

static int synthetic_open(const char *path, int flags) {
    assert(flags & O_CLOEXEC);
    int fd;
    if (strcmp(path, "/synthetic-namespace") == 0) {
        assert((flags & O_ACCMODE) == O_RDONLY && namespace_fd == -1);
        fd = __real_open(metadata_path, flags);
        assert(fd > STDERR_FILENO);
        namespace_fd = fd;
    } else if (strcmp(path, "/proc/42/cgroup") == 0) {
        assert((flags & O_ACCMODE) == O_RDONLY && metadata_fd == -1);
        fd = __real_open(metadata_path, flags);
        assert(fd > STDERR_FILENO);
        metadata_fd = fd;
    } else {
        assert(strcmp(path, "/sys/fs/cgroup//synthetic/cgroup.procs") == 0);
        assert((flags & O_ACCMODE) == O_WRONLY && (flags & O_APPEND));
        assert(metadata_closed && migration_fd == -1);
        fd = __real_open(migration_path, flags);
        assert(fd > STDERR_FILENO);
        migration_fd = fd;
    }
    int descriptor_flags = fcntl(fd, F_GETFD);
    assert(descriptor_flags >= 0 && (descriptor_flags & FD_CLOEXEC));
    return fd;
}

int __wrap_open(const char *path, int flags, ...) { return synthetic_open(path, flags); }
int __wrap_open64(const char *path, int flags, ...) { return synthetic_open(path, flags); }
int __wrap___open_2(const char *path, int flags) { return synthetic_open(path, flags); }
int __wrap___open64_2(const char *path, int flags) { return synthetic_open(path, flags); }

int __wrap_close(int fd) {
    assert(fd != STDIN_FILENO);
    if (fd == namespace_fd && !namespace_closed) {
        assert(namespace_calls == 1);
        namespace_closed = 1;
    } else if (fd == metadata_fd && !metadata_closed)
        metadata_closed = 1;
    else {
        assert(fd == migration_fd && metadata_closed && !migration_closed);
        migration_closed = 1;
    }
    return __real_close(fd);
}

int __wrap_statfs(const char *path, struct statfs *result) {
    assert(strcmp(path, "/sys/fs/cgroup") == 0);
    memset(result, 0, sizeof(*result));
    result->f_type = 0x63677270;
    return 0;
}

int __wrap_execvp(const char *file, char *const argv[]) {
    assert(strcmp(file, "synthetic-no-command") == 0 && argv[1] == NULL);
    assert(metadata_closed && migration_closed && namespace_closed && namespace_calls == 1);
    errno = 0;
    assert(fcntl(migration_fd, F_GETFD) == -1 && errno == EBADF);
    FILE *input = fopen(migration_path, "r");
    assert(input != NULL);
    char actual[64] = {0}, expected[64];
    size_t count = fread(actual, 1, sizeof(actual) - 1, input);
    assert(count > 0 && count < sizeof(actual) - 1 && feof(input));
    assert(fclose(input) == 0);
    assert(snprintf(expected, sizeof(expected), "%zu", (size_t)getpid()) > 0);
    assert(strcmp(actual, expected) == 0);
    assert(fcntl(STDIN_FILENO, F_GETFD) == stdin_flags);
    puts("nsenter synthetic descriptor lifetime, close-on-exec and stdin preservation: passed; namespace, credential and command execution trapped");
    assert(fflush(stdout) == 0);
    /* Successful exec replaces the process and does not invoke its atexit hooks. */
    _Exit(EXIT_SUCCESS);
}

/* Simulate one transition on an ordinary file; never call the real setns. */
int __wrap_setns(int fd, int type) {
    assert(fd == namespace_fd && type == CLONE_NEWCGROUP && namespace_calls == 0);
    namespace_calls++;
    return 0;
}
/* Trap all other namespace/credential/process operations in this fixed path. */
int __wrap_unshare(int flags) { (void)flags; abort(); }
int __wrap_setuid(uid_t uid) { (void)uid; abort(); }
int __wrap_setgid(gid_t gid) { (void)gid; abort(); }
int __wrap_setgroups(size_t count, const gid_t *groups) {
    (void)count; (void)groups; abort();
}
int __wrap_chroot(const char *path) { (void)path; abort(); }
int __wrap_fchdir(int fd) { (void)fd; abort(); }
pid_t __wrap_fork(void) { abort(); }
long __wrap_syscall(long number, ...) { (void)number; abort(); }

int main(void) {
    stdin_flags = fcntl(STDIN_FILENO, F_GETFD);
    assert(stdin_flags >= 0);
    int fd = __real_open(metadata_path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    assert(fd > STDERR_FILENO);
    const char record[] = "0::/synthetic\n";
    assert(write(fd, record, sizeof(record) - 1) == (ssize_t)sizeof(record) - 1);
    assert(__real_close(fd) == 0);
    fd = __real_open(migration_path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    assert(fd > STDERR_FILENO && __real_close(fd) == 0);
    char *argv[] = {"nsenter", "--target", "42", "--cgroup=/synthetic-namespace",
                    "--join-cgroup", "synthetic-no-command", NULL};
    mediguard_nsenter_main(6, argv);
    abort();
}
