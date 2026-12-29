SECTIONS
{
  .text : { KEEP(*(.fixed_vectors .application_vectors)) *(.text*) }
}
