// Runs a sequence on the host. The sections are linker-like symbols placed over ordinary variables, so the compiler
// does not know that they overlap, the same as on a target. Build with optimization to check the barriers.
#include "Sections.h"

#include <cstdio>

using namespace startup::sections;

extern "C"
{
    struct Zeroed { short level; bool ready; } zeroed;
    struct Loaded { short level; bool ready; } loaded;
    // Only the assembly below refers to it, LTO drops it otherwise
    [[gnu::used]] extern const Loaded image = {7, true};

    extern std::uint32_t zeroed_start, zeroed_end;
    extern std::uint32_t loaded_start, loaded_end, image_start;
}
static_assert(sizeof(Zeroed) == sizeof(std::uint32_t) && sizeof(Loaded) == sizeof(std::uint32_t));

__asm__(".globl zeroed_start, zeroed_end, loaded_start, loaded_end, image_start\n"
        ".set zeroed_start, zeroed\n .set zeroed_end, zeroed + 4\n"
        ".set loaded_start, loaded\n .set loaded_end, loaded + 4\n"
        ".set image_start, image\n");

int calls;
int failures;

void check(const bool condition, const char* what)
{
    if (!condition)
    {
        std::printf("FAILED: %s\n", what);
        ++failures;
    }
}

[[gnu::always_inline]] inline void before_memory()
{
    check(calls++ == 0, "the first hook runs first");
    zeroed = {3, true};
    loaded = {3, false};
}

[[gnu::always_inline]] inline void between()
{
    check(calls++ == 1, "the second hook runs between the sections");
    check(zeroed.level == 0 && !zeroed.ready, "Zero is visible to the next hook");
    check(loaded.level == 3 && !loaded.ready, "Copy has not run yet");
}

[[gnu::always_inline]] inline void after_memory()
{
    check(calls++ == 2, "the third hook runs after the sections");
    check(loaded.level == 7 && loaded.ready, "Copy is visible to the next hook");
}

void constructor() { check(calls++ == 3, "function tables run at their place"); }
FuncPtr table[] = {constructor};
struct Table
{
    static FuncPtr* start() { return table; }
    static FuncPtr* end() { return table + 1; }
};

using Sequence = Runner<
    Hook<before_memory>,
    Runner<
        Zero<VmaSection<&zeroed_start, &zeroed_end>>,
        Runner<Hook<between>>,
        Copy<LmaVmaSection<&image_start, &loaded_start, &loaded_end>>>,
    Runner<>,
    Hook<after_memory>,
    Runner<Call<Table>>>;

static_assert(CallFree<Runner<>> && CallFree<Runner<Hook<constructor>>> && !CallFree<Sequence>);
static_assert(CallFree<Runner<Runner<Hook<constructor>>, Runner<>>> && !CallFree<Runner<Runner<Runner<Call<Table>>>>>);

int main()
{
    Sequence::run();
    check(calls == 4, "every step runs once");
    return failures != 0;
}
