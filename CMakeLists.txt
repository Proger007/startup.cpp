cmake_minimum_required(VERSION 3.23)

project(startup_cpp LANGUAGES CXX)

include(cmake/startup_link.cmake)

# startup.cpp is compiled as a part of every executable that links this target. It takes everything from
# that executable: the include path to board.h, CPU flags, optimization, LTO, -fno-builtin.
# Link it to executables only: a library in between would get its own copy of the startup.
add_library(startup_cpp INTERFACE)
add_library(startup::startup ALIAS startup_cpp)

target_sources(startup_cpp INTERFACE ${CMAKE_CURRENT_SOURCE_DIR}/startup/startup.cpp)
target_include_directories(startup_cpp INTERFACE
        ${CMAKE_CURRENT_SOURCE_DIR}/core
        ${CMAKE_CURRENT_SOURCE_DIR}/soc/arm
)
target_compile_features(startup_cpp INTERFACE cxx_std_20)

option(STARTUP_BUILD_EXAMPLES "Build the startup.cpp examples" ${PROJECT_IS_TOP_LEVEL})
if(STARTUP_BUILD_EXAMPLES)
    add_subdirectory(examples)
endif()
