#include <xc.h>
#include <stdint.h>
#include "../clb_test_config.h"
#include "../clb16/clb16.h"
#include "../clb16/dbg16.h"
#if CLB_TEST == 10
/* autoload test: the bitstream (clb-auto/gen/bitstream.c, openclb --autoload 0x3F00 --format c) is loaded by the chip
   at start-up (CLBSU = ON, CLBSA = 0x3F in main.c). The firmware does NOT load it: clock, enable, read. */
void autotest_main(void)
{
    CLB16_SetClock(CLB16_CLK_LFINTOSC);
    CLB16_Enable();
    for (;;) {
        uint8_t a = (uint8_t)CLB16_SwoutRead();
        __delay_ms(20);
        uint8_t b = (uint8_t)CLB16_SwoutRead();
        dbg_puts("AUTO CLBSWOUT "); dbg_dec(a); dbg_puts(" -> "); dbg_dec(b); dbg_puts(" after 20 ms\r\n");
        __delay_ms(300);
    }
}
#else
typedef int auto_unused_t;
#endif
