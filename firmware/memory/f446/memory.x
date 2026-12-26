/* STM32F446RET6, ST DS10693. Contiguous SRAM1 and SRAM2. */
MEMORY
{
  FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 512K
  RAM (xrw) : ORIGIN = 0x20000000, LENGTH = 128K
}

/* Must match Hopter's contiguous stack configuration. */
_contiguous_stack_length = 0x1000;
