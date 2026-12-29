add_app(working_directory -Lboards -Tboard.ld)
startup_vector_section(working_directory)

add_app(working_directory_include -T${CMAKE_BINARY_DIR}/scripts/top.ld)
startup_vector_section(working_directory_include)
