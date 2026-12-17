// SPDX-License-Identifier: MIT
// AArch64 Linux PID 1. Diagnostic output only; no mounts, disks or shell.
.section .text
.global _start
_start:
    mov x0, #1
    adr x1, marker
    mov x2, #marker_len
    mov x8, #64
    svc #0
    mov x0, #-100
    adr x1, kmsg
    mov x2, #1
    movk x2, #8, lsl #16
    mov x3, #0
    mov x8, #56
    svc #0
    tbnz x0, #63, idle
    adr x1, logline
    mov x2, #logline_len
    mov x8, #64
    svc #0
idle:
    // ppoll with no files and no timeout: keep PID 1 alive without busy-waiting.
    mov x0, #0
    mov x1, #0
    mov x2, #0
    mov x3, #0
    mov x4, #0
    mov x8, #73
    svc #0
    b idle
marker:
    .ascii "JZ02V10_RAM_PROBE: INIT_OK (no storage mounted)\n"
.equ marker_len, . - marker
logline:
    .ascii "<5>JZ02V10_RAM_PROBE: INIT_OK (no storage mounted)\n"
.equ logline_len, . - logline
kmsg:
    .asciz "/dev/kmsg"
.section .note.GNU-stack,"",%progbits
