MEMORY { RAM : o = 0x20100000, l = 0x00100000 }
SECTIONS { .text > RAM  .data > RAM  .bss > RAM }
