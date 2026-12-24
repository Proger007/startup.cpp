cmake_minimum_required(VERSION 3.23)

# Uses startup.cpp the same way as an upper project does: everything specific to a board lives here.
project(startup_cpp_examples LANGUAGES C CXX ASM)

include(cmake/boards.cmake)

add_executable(blink
        main.cpp
        ${STARTUP_BOARD_SOURCES}
)
target_include_directories(blink PRIVATE ${STARTUP_BOARD_DIRS})
target_compile_definitions(blink PRIVATE ${STARTUP_DEVICE_DEFINES})
target_link_libraries(blink PRIVATE startup::startup)
startup_link(blink ${STARTUP_LDSCRIPT} ${STARTUP_LDSCRIPT_INCLUDES})
