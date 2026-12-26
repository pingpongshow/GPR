/* Minimal newlib-nano system calls (no console on stdio; logging goes through link_printf). */
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/stat.h>

extern uint8_t _end;      /* end of .bss (linker) */
extern uint8_t _estack;   /* top of stack */
extern uint32_t _Min_Stack_Size;

void *_sbrk(ptrdiff_t incr)
{
    static uint8_t *heap = NULL;
    const uint8_t *limit = &_estack - (uintptr_t)&_Min_Stack_Size;
    if (!heap)
        heap = &_end;
    if (heap + incr > limit) {
        errno = ENOMEM;
        return (void *)-1;
    }
    uint8_t *prev = heap;
    heap += incr;
    return prev;
}

int _write(int fd, const char *buf, int len) { (void)fd; (void)buf; return len; }
int _read(int fd, char *buf, int len) { (void)fd; (void)buf; (void)len; return 0; }
int _close(int fd) { (void)fd; return -1; }
int _lseek(int fd, int ptr, int dir) { (void)fd; (void)ptr; (void)dir; return 0; }
int _fstat(int fd, struct stat *st) { (void)fd; st->st_mode = S_IFCHR; return 0; }
int _isatty(int fd) { (void)fd; return 1; }
int _getpid(void) { return 1; }
int _kill(int pid, int sig) { (void)pid; (void)sig; errno = EINVAL; return -1; }
void _exit(int status) { (void)status; for (;;) { } }
