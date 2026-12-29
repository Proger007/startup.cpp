# An upper project for tests/check_vector_section.sh. It is configured only: the script reads compile_commands.json.
cmake_minimum_required(VERSION 3.23)
project(vector_section LANGUAGES CXX)

set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
add_subdirectory(../.. startup)
add_custom_target(nothing)

function(add_app name)
    add_executable(${name})
    target_link_libraries(${name} PRIVATE startup::startup)
    target_link_options(${name} PRIVATE ${ARGN})
endfunction()

set(ld ${CMAKE_CURRENT_SOURCE_DIR}/vectors.ld)

if(CASE STREQUAL "FLAGS")
    add_app(flags)
    startup_vector_section(flags)
elseif(CASE STREQUAL "NO_SCRIPT")
    # The options with a section address are not scripts
    add_app(no_script -Ttext=0 -Wl,-Tdata=0x20000000 -Wl,-Ttext-segment=0)
    startup_vector_section(no_script)
elseif(CASE STREQUAL "GENEX")
    add_app(genex "-T$<1:${ld}>")
    startup_vector_section(genex)
elseif(CASE STREQUAL "AMBIGUOUS")
    add_app(ambiguous)
    startup_link(ambiguous ambiguous.ld)
elseif(CASE STREQUAL "EXTERNAL")
    add_app(external)
    startup_link(external ${SCRIPT})
elseif(CASE STREQUAL "WORKING_DIRECTORY")
    # The same relative path is a different script for Ninja and for Make
    configure_file(intvecs.ld ${CMAKE_BINARY_DIR}/boards/board.ld COPYONLY)
    configure_file(vectors.ld ${CMAKE_BINARY_DIR}/app/boards/board.ld COPYONLY)
    configure_file(intvecs.ld ${CMAKE_BINARY_DIR}/included.ld COPYONLY)
    configure_file(vectors.ld ${CMAKE_BINARY_DIR}/app/included.ld COPYONLY)
    file(WRITE ${CMAKE_BINARY_DIR}/scripts/top.ld "INCLUDE included.ld\n")
    add_subdirectory(app)
elseif(CASE MATCHES "^GENEX_INCLUDE")
    # A library directory that is not known at configure time can have another vectors.ld
    file(WRITE ${CMAKE_BINARY_DIR}/scripts/top.ld "INCLUDE vectors.ld\n")
    add_app(genex_include -T${CMAKE_BINARY_DIR}/scripts/top.ld)
    if(CASE STREQUAL "GENEX_INCLUDE")
        target_link_directories(genex_include PRIVATE $<1:/nothing> .)
    elseif(CASE STREQUAL "GENEX_INCLUDE_OPTION")
        target_link_options(genex_include PRIVATE $<1:-L/nothing> -L${CMAKE_CURRENT_SOURCE_DIR})
    elseif(CASE STREQUAL "GENEX_INCLUDE_AFTER")
        target_link_directories(genex_include PRIVATE . $<1:/nothing>)
    endif()
    startup_vector_section(genex_include LDSCRIPT ${CMAKE_BINARY_DIR}/scripts/top.ld)
elseif(CASE STREQUAL "GENEX_OPTION")
    add_app(genex_option -T${ld} $<1:-Tintvecs.ld>)
    startup_vector_section(genex_option)
elseif(CASE STREQUAL "GENEX_DIRECTORY")
    add_app(genex_directory -Tvectors.ld)
    target_link_directories(genex_directory PRIVATE $<1:/nothing> .)
    startup_vector_section(genex_directory)
else()
    add_app(unset)

    add_app(property)
    set_property(TARGET property PROPERTY STARTUP_VECTOR_SECTION .from_property)

    add_app(linked)
    startup_link(linked vectors.ld)

    # The property wins, also when it is set after the call
    add_app(linked_property)
    startup_link(linked_property vectors.ld)
    set_property(TARGET linked_property PROPERTY STARTUP_VECTOR_SECTION .from_property)

    add_app(linked_script)
    startup_link(linked_script vectors.ld)
    startup_vector_section(linked_script LDSCRIPT intvecs.ld)

    # Generator expressions with other options do not matter
    add_app(genex_other -T${ld} $<1:-Wl,--gc-sections> $<1:-Wl,-Tdata=0>)
    startup_vector_section(genex_other)

    # Spellings of the linker options
    add_app(separate -T ${ld})
    add_app(shell "SHELL:-T ${ld}")
    add_app(linker LINKER:-T,${ld})
    add_app(linker_shell "LINKER:SHELL:-T ${ld}")
    add_app(driver -Wl,--gc-sections,-T${ld})
    add_app(lld -fuse-ld=lld -Wl,--script=${ld})
    add_app(relative -L${CMAKE_CURRENT_SOURCE_DIR} -Tvectors.ld)
    foreach(name separate shell linker linker_shell driver lld relative)
        startup_vector_section(${name})
    endforeach()

    add_app(directories -Tvectors.ld)
    target_link_directories(directories PRIVATE .)
    startup_vector_section(directories)

    # The options can be added after the call
    add_app(late)
    startup_vector_section(late)
    target_link_options(late PRIVATE -T${ld})
endif()
