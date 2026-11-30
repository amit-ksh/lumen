/*
 * bedside-sim - SYNTHETIC networked bedside-device simulator for the Lumen
 * QNX 8.0 lab (ADR-0065).
 *
 * LAB ONLY. This is not a medical device, not clinical software and not a
 * Lumen agent. It is the monitored *subject*: it generates a labelled
 * synthetic waveform (sine + noise, no patient meaning) and emits synthetic
 * lab traffic to lab addresses and reserved names (*.example) so that passive,
 * agentless monitoring has something deterministic to explain.
 *
 * QNX features used:
 *   - threads with explicit real-time priorities (SCHED_RR) via pthread attrs
 *   - a timer (timer_create + SIGEV_PULSE) delivering pulses on a channel
 *     (ChannelCreate / ConnectAttach / MsgReceivePulse)
 *   - a resource manager (dispatch + iofunc) at /dev/lumen-sim
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <math.h>
#include <netdb.h>
#include <netinet/in.h>
#include <poll.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/resmgr.h>
#include <sys/siginfo.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define SIM_VERSION "1"
#define SIM_DEVICE_DEFAULT "/dev/lumen-sim"
#define SAMPLE_HZ 10
#define BURST_FACTOR 50
#define BURST_SECONDS 60
#define PULSE_CODE_TICK (_PULSE_CODE_MINAVAIL + 1)
#define PULSE_CODE_STOP (_PULSE_CODE_MINAVAIL + 2)
#define RM_PULSE_STOP (_PULSE_CODE_MINAVAIL + 3)

enum mode { M_NORMAL, M_NEW_PEER, M_NEW_PORT, M_BURST, M_UNAPPROVED, M_COUNT };
static const char *const mode_names[M_COUNT] = {
    "normal", "new-peer", "new-port", "burst", "unapproved-name"};

struct cfg {
    const char *tel_host;
    int tel_port;
    const char *hb_host;
    int hb_port;
    const char *ntp_host;
    int ntp_port;
    const char *alt_host; /* new-peer target */
    int alt_port;
    int new_port; /* new-port destination port on tel_host */
    const char *dev_path;
    int tel_ms;
    int hb_s;
    int ntp_s;
    int dns_s;
    int duration_s;
    int prio_sampler, prio_sender, prio_house, prio_rm;
};

static struct cfg C = {
    "10.0.2.2", 5683, "10.0.2.2", 7400, "10.0.2.2", 123, "10.0.2.2", 6683, 5999,
    SIM_DEVICE_DEFAULT, 1000, 30, 300, 60, 0, 30, 20, 10, 15};

struct stats {
    unsigned long udp_sent, udp_err, udp_alt, udp_newport;
    unsigned long tcp_ok, tcp_refused, tcp_fail;
    unsigned long ntp_q, ntp_r;
    unsigned long dns_q, dns_fail;
    unsigned long samples;
    unsigned long mode_changes;
};

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cond; /* CLOCK_MONOTONIC condvar, see main */
static struct stats S;
static enum mode g_mode = M_NORMAL;
static unsigned g_mode_epoch;
static int64_t g_burst_until_ms;
static double g_last_value;
static unsigned g_seq;
static volatile sig_atomic_t g_stop;
static int64_t g_start_ms;

static pthread_t t_sampler, t_sender, t_house, t_rm;
static int g_chid = -1, g_coid = -1;
static int g_rm_coid = -1;

static int64_t mono_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

/* Interruptible sleep: returns early when stop or a mode change is signalled. */
static void nap_ms(int ms) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    ts.tv_sec += ms / 1000;
    ts.tv_nsec += (long)(ms % 1000) * 1000000L;
    if (ts.tv_nsec >= 1000000000L) {
        ts.tv_sec++;
        ts.tv_nsec -= 1000000000L;
    }
    pthread_mutex_lock(&g_lock);
    if (!g_stop)
        pthread_cond_timedwait(&g_cond, &g_lock, &ts);
    pthread_mutex_unlock(&g_lock);
}

#define BUMP(field)                                                            \
    do {                                                                       \
        pthread_mutex_lock(&g_lock);                                           \
        S.field++;                                                             \
        pthread_mutex_unlock(&g_lock);                                         \
    } while (0)

static void logf_(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void logf_(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    fprintf(stderr, "bedside-sim: ");
    vfprintf(stderr, fmt, ap);
    fprintf(stderr, "\n");
    va_end(ap);
}

/* ---------------------------------------------------------------- mode */

static enum mode get_mode(void) {
    pthread_mutex_lock(&g_lock);
    enum mode m = g_mode;
    pthread_mutex_unlock(&g_lock);
    return m;
}

static void set_mode(enum mode m) {
    pthread_mutex_lock(&g_lock);
    g_mode = m;
    g_mode_epoch++;
    S.mode_changes++;
    g_burst_until_ms = (m == M_BURST) ? mono_ms() + BURST_SECONDS * 1000 : 0;
    pthread_cond_broadcast(&g_cond);
    pthread_mutex_unlock(&g_lock);
    logf_("mode -> %s", mode_names[m]);
}

static int parse_mode(const char *s, enum mode *out) {
    for (int i = 0; i < M_COUNT; i++) {
        if (strcasecmp(s, mode_names[i]) == 0) {
            *out = (enum mode)i;
            return 0;
        }
    }
    return -1;
}

/* -------------------------------------------------------------- network */

static int resolve(const char *host, int port, struct sockaddr_storage *ss,
                   socklen_t *len, int type) {
    struct addrinfo hints, *res = NULL;
    char ps[16];
    memset(&hints, 0, sizeof hints);
    hints.ai_family = AF_INET;
    hints.ai_socktype = type;
    snprintf(ps, sizeof ps, "%d", port);
    if (getaddrinfo(host, ps, &hints, &res) != 0 || res == NULL)
        return -1;
    memcpy(ss, res->ai_addr, res->ai_addrlen);
    *len = res->ai_addrlen;
    freeaddrinfo(res);
    return 0;
}

static void udp_send_to(int fd, const char *host, int port, const char *msg,
                        unsigned long *counter) {
    struct sockaddr_storage ss;
    socklen_t sl;
    if (resolve(host, port, &ss, &sl, SOCK_DGRAM) != 0) {
        BUMP(udp_err);
        return;
    }
    if (sendto(fd, msg, strlen(msg), 0, (struct sockaddr *)&ss, sl) < 0) {
        BUMP(udp_err);
        return;
    }
    pthread_mutex_lock(&g_lock);
    S.udp_sent++;
    if (counter)
        (*counter)++;
    pthread_mutex_unlock(&g_lock);
}

/* connect, send a short line, close. ECONNREFUSED is counted, not fatal. */
static void tcp_heartbeat(void) {
    struct sockaddr_storage ss;
    socklen_t sl;
    if (resolve(C.hb_host, C.hb_port, &ss, &sl, SOCK_STREAM) != 0) {
        BUMP(tcp_fail);
        return;
    }
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) {
        BUMP(tcp_fail);
        return;
    }
    int ok = 0;
    struct timeval tv = {3, 0};
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    if (connect(fd, (struct sockaddr *)&ss, sl) == 0) {
        char line[96];
        snprintf(line, sizeof line, "LUMEN-SIM-SYNTH heartbeat v" SIM_VERSION " up_s=%lld\n",
                 (long long)((mono_ms() - g_start_ms) / 1000));
        if (send(fd, line, strlen(line), 0) > 0)
            ok = 1;
    } else if (errno == ECONNREFUSED) {
        BUMP(tcp_refused);
        close(fd);
        return;
    }
    close(fd);
    if (ok)
        BUMP(tcp_ok);
    else
        BUMP(tcp_fail);
}

/* Minimal SNTP client query. Does not touch the system clock. */
static void ntp_query(void) {
    struct sockaddr_storage ss;
    socklen_t sl;
    unsigned char pkt[48];
    if (resolve(C.ntp_host, C.ntp_port, &ss, &sl, SOCK_DGRAM) != 0)
        return;
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return;
    memset(pkt, 0, sizeof pkt);
    pkt[0] = 0x23; /* LI=0, VN=4, Mode=3 (client) */
    if (sendto(fd, pkt, sizeof pkt, 0, (struct sockaddr *)&ss, sl) == (ssize_t)sizeof pkt) {
        BUMP(ntp_q);
        struct pollfd p = {fd, POLLIN, 0};
        if (poll(&p, 1, 2000) > 0 && recv(fd, pkt, sizeof pkt, 0) > 0)
            BUMP(ntp_r);
    }
    close(fd);
}

static void dns_lookup(const char *name) {
    struct addrinfo hints, *res = NULL;
    memset(&hints, 0, sizeof hints);
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    BUMP(dns_q);
    int rc = getaddrinfo(name, NULL, &hints, &res);
    if (rc != 0)
        BUMP(dns_fail);
    if (res)
        freeaddrinfo(res);
}

/* ---------------------------------------------------------------- threads */

/* Sampler: timer -> pulse -> MsgReceivePulse; synthetic sine + noise. */
static void *sampler_main(void *arg) {
    (void)arg;
    struct sigevent ev;
    timer_t tm;
    struct itimerspec its;
    long period_ns = 1000000000L / SAMPLE_HZ;
    uint32_t rng = 12345u;
    unsigned n = 0;

    SIGEV_PULSE_INIT(&ev, g_coid, C.prio_sampler, PULSE_CODE_TICK, 0); /* explicit pulse prio */
    if (timer_create(CLOCK_MONOTONIC, &ev, &tm) != 0) {
        logf_("timer_create failed: %s", strerror(errno));
        return NULL;
    }
    its.it_value.tv_sec = 0;
    its.it_value.tv_nsec = period_ns;
    its.it_interval = its.it_value;
    timer_settime(tm, 0, &its, NULL);

    for (;;) {
        struct _pulse pulse;
        if (MsgReceivePulse(g_chid, &pulse, sizeof pulse, NULL) == -1) {
            if (errno == EINTR)
                continue;
            break;
        }
        if (pulse.code == PULSE_CODE_STOP)
            break;
        if (pulse.code != PULSE_CODE_TICK)
            continue;
        rng = rng * 1664525u + 1013904223u;
        double noise = ((double)(rng >> 8) / 16777216.0 - 0.5) * 0.4;
        double v = sin(2.0 * M_PI * 0.5 * ((double)n / SAMPLE_HZ)) + noise;
        n++;
        pthread_mutex_lock(&g_lock);
        g_last_value = v;
        g_seq++;
        S.samples++;
        pthread_mutex_unlock(&g_lock);
    }
    timer_delete(tm);
    return NULL;
}

/* Sender: telemetry UDP; scenario modes change destinations and rate. */
static void *sender_main(void *arg) {
    (void)arg;
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) {
        logf_("udp socket failed: %s", strerror(errno));
        return NULL;
    }
    while (!g_stop) {
        enum mode m = get_mode();
        double v;
        unsigned seq;
        char msg[96];
        pthread_mutex_lock(&g_lock);
        v = g_last_value;
        seq = g_seq;
        pthread_mutex_unlock(&g_lock);
        snprintf(msg, sizeof msg, "LUMEN-SIM-SYNTH v" SIM_VERSION " seq=%u val=%.3f mode=%s", seq, v,
                 mode_names[m]);
        udp_send_to(fd, C.tel_host, C.tel_port, msg, NULL);
        if (m == M_NEW_PEER)
            udp_send_to(fd, C.alt_host, C.alt_port, msg, &S.udp_alt);
        if (m == M_NEW_PORT)
            udp_send_to(fd, C.tel_host, C.new_port, msg, &S.udp_newport);
        int wait = C.tel_ms;
        if (m == M_BURST) {
            wait = C.tel_ms / BURST_FACTOR;
            if (wait < 1)
                wait = 1;
        }
        nap_ms(wait);
    }
    close(fd);
    return NULL;
}

/* Housekeeping: heartbeat, NTP, DNS, burst expiry. Lowest priority. */
static void *house_main(void *arg) {
    (void)arg;
    int64_t next_hb = 0, next_ntp = 0, next_dns = 0, next_un = 0;
    unsigned seen_epoch = 0;
    while (!g_stop) {
        int64_t now = mono_ms();
        unsigned epoch;
        enum mode m;
        int64_t until;
        pthread_mutex_lock(&g_lock);
        m = g_mode;
        epoch = g_mode_epoch;
        until = g_burst_until_ms;
        pthread_mutex_unlock(&g_lock);
        if (m == M_BURST && until && now >= until) {
            set_mode(M_NORMAL);
            m = M_NORMAL;
        }
        if (epoch != seen_epoch) {
            seen_epoch = epoch;
            next_un = 0;
        }
        if (now >= next_dns) {
            dns_lookup("central.lab.example");
            next_dns = now + (int64_t)C.dns_s * 1000;
        }
        if (m == M_UNAPPROVED && now >= next_un) {
            dns_lookup("unapproved.lab.example");
            next_un = now + 10000;
        }
        if (now >= next_hb) {
            tcp_heartbeat();
            next_hb = mono_ms() + (int64_t)C.hb_s * 1000;
        }
        if (now >= next_ntp) {
            ntp_query();
            next_ntp = mono_ms() + (int64_t)C.ntp_s * 1000;
        }
        nap_ms(500);
    }
    return NULL;
}

/* -------------------------------------------------------- resource manager */

static int fmt_thread(char *out, size_t n, const char *name, pthread_t t) {
    int policy;
    struct sched_param sp;
    if (pthread_getschedparam(t, &policy, &sp) != 0)
        return snprintf(out, n, " %s=?", name);
    return snprintf(out, n, " %s=%d/%s", name, sp.sched_priority,
                    policy == SCHED_RR ? "RR" : policy == SCHED_FIFO ? "FIFO" : "OTHER");
}

static size_t build_status(char *buf, size_t n) {
    struct stats s;
    enum mode m;
    unsigned long long up;
    pthread_mutex_lock(&g_lock);
    s = S;
    m = g_mode;
    pthread_mutex_unlock(&g_lock);
    up = (unsigned long long)((mono_ms() - g_start_ms) / 1000);
    size_t o = (size_t)snprintf(
        buf, n,
        "lumen-sim synthetic=1 v" SIM_VERSION " mode=%s uptime_s=%llu packets_sent=%lu udp_errors=%lu "
        "alt_peer=%lu new_port=%lu tcp_ok=%lu tcp_refused=%lu tcp_fail=%lu ntp_q=%lu ntp_r=%lu "
        "dns_q=%lu dns_fail=%lu samples=%lu mode_changes=%lu prio(policy):",
        mode_names[m], up, s.udp_sent, s.udp_err, s.udp_alt, s.udp_newport, s.tcp_ok, s.tcp_refused,
        s.tcp_fail, s.ntp_q, s.ntp_r, s.dns_q, s.dns_fail, s.samples, s.mode_changes);
    if (o < n)
        o += (size_t)fmt_thread(buf + o, n - o, "sampler", t_sampler);
    if (o < n)
        o += (size_t)fmt_thread(buf + o, n - o, "sender", t_sender);
    if (o < n)
        o += (size_t)fmt_thread(buf + o, n - o, "housekeeping", t_house);
    if (o < n)
        o += (size_t)fmt_thread(buf + o, n - o, "resmgr", t_rm);
    if (o < n)
        o += (size_t)snprintf(buf + o, n - o, "\n");
    return o < n ? o : n - 1;
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb) {
    static char buf[768];
    int st = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (st != EOK)
        return st;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;
    size_t nbytes = 0;
    if (ocb->offset == 0) { /* one-line status; later reads see EOF */
        size_t len = build_status(buf, sizeof buf);
        nbytes = len < msg->i.nbytes ? len : msg->i.nbytes;
    }
    _IO_SET_READ_NBYTES(ctp, nbytes);
    if (nbytes > 0) {
        SETIOV(ctp->iov, buf, nbytes);
        ocb->offset += nbytes;
        ocb->attr->flags |= IOFUNC_ATTR_ATIME;
        return _RESMGR_NPARTS(1);
    }
    return _RESMGR_NPARTS(0);
}

static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb) {
    char buf[64];
    int st = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (st != EOK)
        return st;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;
    size_t n = msg->i.nbytes;
    if (n == 0 || n >= sizeof buf)
        return EINVAL; /* bounded input */
    if (resmgr_msgread(ctp, buf, n, sizeof(msg->i)) != (int)n)
        return EIO;
    buf[n] = '\0';
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == '\r' || buf[n - 1] == ' '))
        buf[--n] = '\0';
    enum mode m;
    if (parse_mode(buf, &m) != 0)
        return EINVAL;
    set_mode(m);
    _IO_SET_WRITE_NBYTES(ctp, msg->i.nbytes);
    ocb->attr->flags |= IOFUNC_ATTR_MTIME | IOFUNC_ATTR_CTIME;
    return _RESMGR_NPARTS(0);
}

static int rm_stop_handler(message_context_t *ctp, int code, unsigned flags, void *h) {
    (void)ctp;
    (void)code;
    (void)flags;
    (void)h;
    g_stop = 1;
    return 0;
}

static dispatch_t *g_dpp;
static void *fallback_main(void *arg);

static void *rm_main(void *arg) {
    resmgr_attr_t rattr;
    resmgr_connect_funcs_t cfuncs;
    resmgr_io_funcs_t ifuncs;
    iofunc_attr_t attr;
    int id = -1;
    const char *used = NULL;
    (void)arg;

    g_dpp = dispatch_create();
    if (g_dpp == NULL) {
        logf_("dispatch_create failed: %s", strerror(errno));
        return NULL;
    }
    memset(&rattr, 0, sizeof rattr);
    rattr.nparts_max = 1;
    rattr.msg_max_size = 2048;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cfuncs, _RESMGR_IO_NFUNCS, &ifuncs);
    ifuncs.read = io_read;
    ifuncs.write = io_write;
    iofunc_attr_init(&attr, S_IFCHR | 0666, NULL, NULL);

    id = resmgr_attach(g_dpp, &rattr, C.dev_path, _FTYPE_ANY, 0, &cfuncs, &ifuncs, &attr);
    if (id < 0) {
        /* Unprivileged users lack PROCMGR_AID_PATHSPACE, so no path can be
         * registered. Fall back to a FIFO + status file (see fallback_main). */
        logf_("resmgr_attach(%s) failed: %s", C.dev_path, strerror(errno));
        dispatch_destroy(g_dpp);
        g_dpp = NULL;
        return fallback_main(NULL);
    }
    used = C.dev_path;
    logf_("resource manager attached at %s", used);

    pulse_attach(g_dpp, 0, RM_PULSE_STOP, rm_stop_handler, NULL);
    g_rm_coid = message_connect(g_dpp, MSG_FLAG_SIDE_CHANNEL);

    dispatch_context_t *ctp = dispatch_context_alloc(g_dpp);
    while (!g_stop) {
        if (dispatch_block(ctp) == NULL) {
            if (errno == EINTR)
                continue;
            break;
        }
        dispatch_handler(ctp);
    }
    dispatch_context_free(ctp);
    resmgr_detach(g_dpp, id, _RESMGR_DETACH_ALL);
    dispatch_destroy(g_dpp);
    return NULL;
}

/* Fallback control plane when the resource manager cannot attach (no path-space
 * privilege): commands via a FIFO, status via a periodically rewritten file. */
#define FB_CTL "/tmp/lumen-sim.ctl"
#define FB_STATUS "/tmp/lumen-sim.status"

static void fb_write_status(void) {
    char buf[768];
    size_t n = build_status(buf, sizeof buf);
    FILE *f = fopen(FB_STATUS ".tmp", "w");
    if (!f)
        return;
    fwrite(buf, 1, n, f);
    fclose(f);
    rename(FB_STATUS ".tmp", FB_STATUS);
    chmod(FB_STATUS, 0644);
}

static void *fallback_main(void *arg) {
    (void)arg;
    unlink(FB_CTL);
    if (mkfifo(FB_CTL, 0666) != 0) {
        logf_("fallback mkfifo(%s) failed: %s", FB_CTL, strerror(errno));
        return NULL;
    }
    chmod(FB_CTL, 0666);
    int fd = open(FB_CTL, O_RDWR | O_NONBLOCK);
    if (fd < 0) {
        logf_("fallback open(%s) failed: %s", FB_CTL, strerror(errno));
        return NULL;
    }
    logf_("FALLBACK control: write modes to %s, read status from %s", FB_CTL, FB_STATUS);
    while (!g_stop) {
        struct pollfd p = {fd, POLLIN, 0};
        if (poll(&p, 1, 500) > 0) {
            char buf[64];
            ssize_t n = read(fd, buf, sizeof buf - 1);
            if (n > 0) {
                buf[n] = '\0';
                for (char *line = strtok(buf, "\n"); line; line = strtok(NULL, "\n")) {
                    size_t l = strlen(line);
                    while (l > 0 && (line[l - 1] == ' ' || line[l - 1] == '\r'))
                        line[--l] = '\0';
                    enum mode m;
                    if (parse_mode(line, &m) == 0)
                        set_mode(m);
                    else
                        logf_("fallback: ignoring unknown mode");
                }
            }
        }
        fb_write_status();
    }
    close(fd);
    unlink(FB_CTL);
    unlink(FB_STATUS);
    return NULL;
}

/* --------------------------------------------------------------- main */

static int start_thread(pthread_t *t, const char *name, int prio, void *(*fn)(void *)) {
    pthread_attr_t a;
    struct sched_param sp;
    pthread_attr_init(&a);
    pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&a, SCHED_RR);
    sp.sched_priority = prio;
    pthread_attr_setschedparam(&a, &sp);
    int rc = pthread_create(t, &a, fn, NULL);
    if (rc != 0) {
        logf_("thread %s at RR prio %d refused (%s); falling back to inherited priority", name, prio,
              strerror(rc));
        pthread_attr_destroy(&a);
        pthread_attr_init(&a);
        rc = pthread_create(t, &a, fn, NULL);
    }
    pthread_attr_destroy(&a);
    if (rc == 0)
        pthread_setname_np(*t, name);
    return rc;
}

static void usage(const char *p) {
    printf("usage: %s [options]\n"
           "  SYNTHETIC LAB SIMULATOR - not a medical device, not an agent.\n"
           "  --telemetry HOST:PORT   UDP telemetry target   (default 10.0.2.2:5683)\n"
           "  --heartbeat HOST:PORT   TCP heartbeat target   (default 10.0.2.2:7400)\n"
           "  --ntp HOST:PORT         NTP query target       (default 10.0.2.2:123)\n"
           "  --alt-peer HOST:PORT    new-peer target        (default 10.0.2.2:6683)\n"
           "  --new-port PORT         new-port destination   (default 5999 on telemetry host)\n"
           "  --telemetry-ms N        telemetry period ms    (default 1000)\n"
           "  --heartbeat-s N         heartbeat period s     (default 30)\n"
           "  --ntp-s N               NTP period s           (default 300)\n"
           "  --dns-s N               DNS period s           (default 60)\n"
           "  --device PATH           resmgr path            (default /dev/lumen-sim)\n"
           "  --mode MODE             initial mode: normal|new-peer|new-port|burst|unapproved-name\n"
           "  --duration N            exit after N seconds (default: run until SIGINT/SIGTERM)\n",
           p);
}

static int hostport(const char *s, const char **host, int *port) {
    char *c = strdup(s), *colon;
    if (!c)
        return -1;
    colon = strrchr(c, ':');
    if (!colon) {
        free(c);
        return -1;
    }
    *colon = '\0';
    int p = atoi(colon + 1);
    if (p < 1 || p > 65535) {
        free(c);
        return -1;
    }
    *host = c; /* intentionally kept for process lifetime */
    *port = p;
    return 0;
}

enum {
    O_TEL = 256, O_HB, O_NTP, O_ALT, O_NEWPORT, O_TELMS, O_HBS, O_NTPS, O_DNSS, O_DEV, O_MODE, O_DUR
};

int main(int argc, char **argv) {
    static const struct option opts[] = {
        {"telemetry", 1, 0, O_TEL},     {"heartbeat", 1, 0, O_HB},    {"ntp", 1, 0, O_NTP},
        {"alt-peer", 1, 0, O_ALT},      {"new-port", 1, 0, O_NEWPORT}, {"telemetry-ms", 1, 0, O_TELMS},
        {"heartbeat-s", 1, 0, O_HBS},   {"ntp-s", 1, 0, O_NTPS},      {"dns-s", 1, 0, O_DNSS},
        {"device", 1, 0, O_DEV},        {"mode", 1, 0, O_MODE},       {"duration", 1, 0, O_DUR},
        {"help", 0, 0, 'h'},            {0, 0, 0, 0}};
    int c;
    enum mode init_mode = M_NORMAL;
    int bad = 0;
    while ((c = getopt_long(argc, argv, "h", opts, NULL)) != -1) {
        switch (c) {
        case O_TEL: bad |= hostport(optarg, &C.tel_host, &C.tel_port); break;
        case O_HB: bad |= hostport(optarg, &C.hb_host, &C.hb_port); break;
        case O_NTP: bad |= hostport(optarg, &C.ntp_host, &C.ntp_port); break;
        case O_ALT: bad |= hostport(optarg, &C.alt_host, &C.alt_port); break;
        case O_NEWPORT:
            C.new_port = atoi(optarg);
            bad |= (C.new_port < 1 || C.new_port > 65535);
            break;
        case O_TELMS: C.tel_ms = atoi(optarg); bad |= (C.tel_ms < 1); break;
        case O_HBS: C.hb_s = atoi(optarg); bad |= (C.hb_s < 1); break;
        case O_NTPS: C.ntp_s = atoi(optarg); bad |= (C.ntp_s < 1); break;
        case O_DNSS: C.dns_s = atoi(optarg); bad |= (C.dns_s < 1); break;
        case O_DEV: C.dev_path = optarg; break;
        case O_MODE: bad |= parse_mode(optarg, &init_mode); break;
        case O_DUR: C.duration_s = atoi(optarg); bad |= (C.duration_s < 0); break;
        case 'h': usage(argv[0]); return 0;
        default: bad = 1;
        }
    }
    if (bad) {
        usage(argv[0]);
        return 2;
    }

    /* signals: block in all threads, handle synchronously in main */
    sigset_t ss;
    sigemptyset(&ss);
    sigaddset(&ss, SIGINT);
    sigaddset(&ss, SIGTERM);
    pthread_sigmask(SIG_BLOCK, &ss, NULL);
    signal(SIGPIPE, SIG_IGN);

    pthread_condattr_t ca;
    pthread_condattr_init(&ca);
    pthread_condattr_setclock(&ca, CLOCK_MONOTONIC);
    pthread_cond_init(&g_cond, &ca);

    g_start_ms = mono_ms();
    g_mode = init_mode;

    g_chid = ChannelCreate(0);
    g_coid = (g_chid < 0) ? -1 : ConnectAttach(0, 0, g_chid, _NTO_SIDE_CHANNEL, 0);
    if (g_chid < 0 || g_coid < 0) {
        logf_("channel setup failed: %s", strerror(errno));
        return 1;
    }
    logf_("SYNTHETIC lab simulator v" SIM_VERSION " starting (not a medical device)");

    start_thread(&t_rm, "resmgr", C.prio_rm, rm_main);
    start_thread(&t_sampler, "sampler", C.prio_sampler, sampler_main);
    start_thread(&t_sender, "sender", C.prio_sender, sender_main);
    start_thread(&t_house, "housekeeping", C.prio_house, house_main);

    int sig = 0;
    if (C.duration_s > 0) {
        struct timespec to = {C.duration_s, 0};
        sig = sigtimedwait(&ss, NULL, &to);
        if (sig < 0)
            logf_("duration of %d s elapsed", C.duration_s);
    } else {
        sigwait(&ss, &sig);
    }
    if (sig > 0)
        logf_("signal %d received", sig);

    /* clean shutdown */
    pthread_mutex_lock(&g_lock);
    g_stop = 1;
    pthread_cond_broadcast(&g_cond);
    pthread_mutex_unlock(&g_lock);
    MsgSendPulse(g_coid, -1, PULSE_CODE_STOP, 0);
    if (g_rm_coid >= 0)
        MsgSendPulse(g_rm_coid, -1, RM_PULSE_STOP, 0);
    pthread_join(t_sampler, NULL);
    pthread_join(t_sender, NULL);
    pthread_join(t_house, NULL);
    pthread_join(t_rm, NULL);

    char buf[768];
    build_status(buf, sizeof buf);
    logf_("final: %s", buf);
    logf_("clean shutdown");
    return 0;
}
