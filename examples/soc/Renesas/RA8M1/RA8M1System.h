//
// Early init hook for RA8M1: a minimal SystemInit, see Drivers/Renesas/system_ra8m1.c.
//

#pragma once

#include "system_ra8m1.h"

namespace soc::renesas::ra8m1::system
{
    struct System
    {
        static constexpr auto InitEarly = SystemInit;
    };
}
