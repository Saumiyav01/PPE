.option norvc
.text
.globl ppe_panic_abort
.type ppe_panic_abort, @function
ppe_panic_abort:
    ebreak
.size ppe_panic_abort, . - ppe_panic_abort

.globl _start
.type _start, @function
_start:
    jal ra, ppe_panic_abort
    j _start
.size _start, . - _start
