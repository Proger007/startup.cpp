# startup_link(<target> <ldscript> [<included ldscript>...])
#
# Optional helper: links <target> with the linker script, adds the script directory to the search path
# (for INCLUDE), relinks when the script changes, and writes a map file next to the ELF.
# Takes the name of the vector table section from the script, see startup_vector_section.cmake.
# CMake does not see INCLUDE inside of the script: list the included scripts too, to relink when they change.
# Relative paths are resolved against the current source directory of the caller.
function(startup_link target ldscript)
    get_filename_component(ldscript ${ldscript} ABSOLUTE)
    get_filename_component(ld_dir ${ldscript} DIRECTORY)
    target_link_options(${target} PRIVATE -T${ldscript} -L${ld_dir} -Wl,-Map=$<TARGET_FILE_DIR:${target}>/${target}.map)
    foreach(script IN ITEMS ${ldscript} LISTS ARGN)
        get_filename_component(script ${script} ABSOLUTE)
        set_property(TARGET ${target} APPEND PROPERTY LINK_DEPENDS ${script})
    endforeach()
    startup_vector_section(${target})
endfunction()
