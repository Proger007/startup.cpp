//
// Early init hook for MCXA156: a minimal SystemInit, see Drivers/NXP/system_mcxa156.c.
//

#pragma once

#include "system_mcxa156.h"

namespace soc::nxp::mcxa156::system
{
    struct System
    {
        static constexpr auto InitEarly = SystemInit;
    };
}
