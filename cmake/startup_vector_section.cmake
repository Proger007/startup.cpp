# The section of the vector table must have the name that the linker script expects, otherwise the linker
# drops the table without an error. The name is selected for every executable, the first match wins:
#
#   1. STARTUP_VECTOR_SECTION property of the executable
#   2. STARTUP_VECTOR_SECTION variable, for all executables. Set it before add_subdirectory(startup.cpp)
#   3. startup_vector_section(<target> LDSCRIPT <file>...)   the name is read from these linker scripts
#   4. startup_vector_section(<target>)                      the same, the scripts are taken from the -T options
#
# startup_link() calls the last one. The work is done at the end of the current directory, so the order of
# the calls does not matter. Reading a linker script needs Python 3.9+, options 1 and 2 do not.

function(startup_vector_section target)
    cmake_parse_arguments(PARSE_ARGV 1 arg "" "" "LDSCRIPT")
    if(arg_UNPARSED_ARGUMENTS OR arg_KEYWORDS_MISSING_VALUES)
        message(FATAL_ERROR "Usage: startup_vector_section(<target> [LDSCRIPT <file>...])")
    endif()
    foreach(script IN LISTS arg_LDSCRIPT)
        get_filename_component(script ${script} ABSOLUTE)
        set_property(TARGET ${target} APPEND PROPERTY _STARTUP_VECTOR_LDSCRIPT ${script})
    endforeach()

    get_property(scheduled TARGET ${target} PROPERTY _STARTUP_VECTOR_SCHEDULED)
    if(NOT scheduled)
        set_property(TARGET ${target} PROPERTY _STARTUP_VECTOR_SCHEDULED ON)
        # EVAL: the arguments of a deferred call are expanded when it runs, ${target} does not exist there
        cmake_language(EVAL CODE "cmake_language(DEFER CALL _startup_resolve_vector_section [[${target}]])")
    endif()
endfunction()

function(_startup_check_section_name name)
    if(NOT name MATCHES "^\\.?[A-Za-z_][A-Za-z0-9_.-]*$")
        message(FATAL_ERROR "startup.cpp: '${name}' is not a valid STARTUP_VECTOR_SECTION name")
    endif()
endfunction()

function(_startup_resolve_vector_section target)
    get_target_property(name ${target} STARTUP_VECTOR_SECTION)
    if(NOT name)
        set(name "${STARTUP_VECTOR_SECTION}")
    endif()
    if(NOT name)
        _startup_read_vector_section(${target} name)
    endif()
    _startup_check_section_name("${name}")
    set_property(TARGET ${target} PROPERTY STARTUP_VECTOR_SECTION "${name}")
    message(STATUS "startup.cpp: ${target} has the vector table in ${name}")
endfunction()

function(_startup_read_vector_section target result)
    set(hint "Set the STARTUP_VECTOR_SECTION property of ${target}, or call startup_vector_section(${target} LDSCRIPT <file>)")

    _startup_parse_link_options(${target} scripts library_dirs)
    get_target_property(explicit_scripts ${target} _STARTUP_VECTOR_LDSCRIPT)
    if(explicit_scripts)
        set(scripts ${explicit_scripts})
    endif()
    if(NOT scripts)
        message(FATAL_ERROR "startup.cpp: no linker script (-T) in the link options of ${target}. "
                "Options of the linked libraries are not checked.\n${hint}")
    endif()

    find_package(Python3 3.9 QUIET COMPONENTS Interpreter)
    if(NOT Python3_Interpreter_FOUND)
        message(FATAL_ERROR "startup.cpp: reading a linker script needs Python 3.9 or higher.\n"
                "Set the STARTUP_VECTOR_SECTION property of ${target} to do without it")
    endif()

    # The linker looks for relative paths in its working directory, then in the library directories.
    # The working directory depends on the generator.
    get_target_property(link_dir ${target} BINARY_DIR)
    if(CMAKE_GENERATOR MATCHES "Ninja")
        set(link_dir "${CMAKE_BINARY_DIR}")
    elseif(NOT CMAKE_GENERATOR MATCHES "Makefiles")
        foreach(path IN LISTS scripts library_dirs)
            if(NOT IS_ABSOLUTE "${path}" AND NOT path MATCHES "\\$<")
                message(FATAL_ERROR "startup.cpp: ${target} has a relative path in the link options: ${path}\n"
                        "It is not known where ${CMAKE_GENERATOR} runs the linker: use an absolute path.\n${hint}")
            endif()
        endforeach()
    endif()
    # The order matters. A generator expression is not known yet: a file found after it can be a wrong one
    set(directories)
    set(directory_options)
    foreach(directory IN LISTS library_dirs)
        if(directory MATCHES "\\$<")
            list(APPEND directory_options --unknown-library-dir)
        else()
            get_filename_component(directory "${directory}" ABSOLUTE BASE_DIR "${link_dir}")
            list(APPEND directory_options "-L${directory}")
        endif()
        list(APPEND directories "${directory}")
    endforeach()
    set(paths)
    foreach(script IN LISTS scripts)
        if(script MATCHES "\\$<")
            message(FATAL_ERROR "startup.cpp: the linker script of ${target} is a generator expression: ${script}\n${hint}")
        endif()
        set(path "${script}")
        if(NOT IS_ABSOLUTE "${script}")
            foreach(directory IN ITEMS "${link_dir}" LISTS directories)
                if(directory MATCHES "\\$<")
                    message(FATAL_ERROR "startup.cpp: cannot tell where the linker of ${target} finds ${script}, "
                            "a library directory is a generator expression: ${directory}\n${hint}")
                elseif(EXISTS "${directory}/${script}")
                    set(path "${directory}/${script}")
                    break()
                endif()
            endforeach()
        endif()
        list(APPEND paths "${path}")
    endforeach()

    set(dependencies "${CMAKE_BINARY_DIR}/CMakeFiles/startup_${target}_ldscripts.txt")
    execute_process(
            COMMAND "${Python3_EXECUTABLE}" -I "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/../tools/find_vector_section.py"
                    ${directory_options} --dependencies "${dependencies}" -- ${paths}
            WORKING_DIRECTORY "${link_dir}"
            RESULT_VARIABLE status
            OUTPUT_VARIABLE name
            ERROR_VARIABLE errors
            OUTPUT_STRIP_TRAILING_WHITESPACE
            ERROR_STRIP_TRAILING_WHITESPACE)
    if(NOT status EQUAL 0)
        message(FATAL_ERROR "startup.cpp: cannot find the vector table section of ${target}\n${errors}\n${hint}")
    elseif(errors)
        message(WARNING "startup.cpp: ${target}: ${errors}")
    endif()

    # Read the name again when a script changes
    file(STRINGS "${dependencies}" files ENCODING UTF-8)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${files})
    set(${result} "${name}" PARENT_SCOPE)
endfunction()

# Linker scripts and library directories from the link options of the target, for GNU ld and lld spellings.
function(_startup_parse_link_options target scripts_result dirs_result)
    separate_arguments(arguments NATIVE_COMMAND "${CMAKE_EXE_LINKER_FLAGS}")
    get_target_property(link_flags ${target} LINK_FLAGS)
    if(link_flags)
        separate_arguments(link_flags NATIVE_COMMAND "${link_flags}")
        list(APPEND arguments ${link_flags})
    endif()
    get_target_property(options ${target} LINK_OPTIONS)
    if(NOT options)
        set(options)
    endif()
    foreach(option IN LISTS options)
        if(option MATCHES "^(LINKER:)?SHELL:(.*)$")
            separate_arguments(option NATIVE_COMMAND "${CMAKE_MATCH_2}")
        elseif(option MATCHES "^LINKER:(.*)$")
            set(option "-Wl,${CMAKE_MATCH_1}")
        endif()
        list(APPEND arguments ${option})
    endforeach()

    set(scripts)
    set(dirs)
    set(next)
    foreach(argument IN LISTS arguments)
        if(argument MATCHES "^-Wl,(.*)$")
            string(REPLACE "," ";" argument "${CMAKE_MATCH_1}")
        endif()
        foreach(token IN LISTS argument)
            if(token STREQUAL "-Xlinker")
                continue()
            elseif(next)
                list(APPEND ${next} "${token}")
                set(next)
            elseif(token MATCHES "^(-T|-dT|--?script|--?default-script)$")
                set(next scripts)
            elseif(token MATCHES "^(-L|--?library-path)$")
                set(next dirs)
            elseif(token MATCHES "^--?(default-)?script=(.+)$")
                list(APPEND scripts "${CMAKE_MATCH_2}")
            elseif(token MATCHES "^--?library-path=(.+)$")
                list(APPEND dirs "${CMAKE_MATCH_1}")
            elseif(token MATCHES "^-T(text|data|bss|(text|rodata|ldata)-segment)(=.*)?$")
                # A section address, not a script
            elseif(token MATCHES "^-T(.+)$")
                list(APPEND scripts "${CMAKE_MATCH_1}")
            elseif(token MATCHES "^-L(.+)$")
                list(APPEND dirs "${CMAKE_MATCH_1}")
            elseif(token MATCHES "\\$<")
                # An option inside of a generator expression, e.g. $<$<CONFIG:Debug>:-Ldebug>
                if(token MATCHES "[:,](-L|--?library-path)")
                    list(APPEND dirs "${token}")
                endif()
                if(token MATCHES "[:,](-T|-dT|--?(default-)?script)" AND
                        NOT token MATCHES "[:,]-T(text|data|bss|(text|rodata|ldata)-segment)")
                    list(APPEND scripts "${token}")
                endif()
            endif()
        endforeach()
    endforeach()
    # target_link_directories() and link_directories(), CMake puts them after the options
    get_target_property(link_directories ${target} LINK_DIRECTORIES)
    if(link_directories)
        list(APPEND dirs ${link_directories})
    endif()
    set(${scripts_result} "${scripts}" PARENT_SCOPE)
    set(${dirs_result} "${dirs}" PARENT_SCOPE)
endfunction()
