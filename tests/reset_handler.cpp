// Runs Reset_Handler of startup.cpp on the host: InitSequence first, then the entry.
#include "board.h"

#include <cstdio>
#include <cstdlib>

uintptr_t stack_top;

// Every call appends its digit
int trace;
void first_hook() { trace = trace * 10 + 1; }
void second_hook() { trace = trace * 10 + 2; }

void TestEntry::run()
{
    if (trace != 12)
    {
        std::printf("FAILED: the hooks must run once each, in order, before the entry. Trace: %d\n", trace);
        std::exit(1);
    }
    std::exit(0);
}

int main() { Reset_Handler(); }
