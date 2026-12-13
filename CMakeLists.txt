cmake_minimum_required(VERSION 3.23)
project(swmmer_engine LANGUAGES C CXX)

# The pinned EPA SWMM submodule builds runswmm, libswmm5, and the libswmm-output that
# swmmer loads through ctypes.
set(SWMM_DIR ${CMAKE_CURRENT_SOURCE_DIR}/extern/Stormwater-Management-Model)

if(NOT EXISTS ${SWMM_DIR}/CMakeLists.txt)
  message(FATAL_ERROR
    "EPA SWMM source missing at ${SWMM_DIR}. "
    "Run: git submodule update --init --recursive")
endif()

# The solver reports its version as, for example, 5.2.4+swmmer.0.3.0.
if(DEFINED SKBUILD_PROJECT_VERSION_FULL)
  string(REGEX REPLACE "[^0-9A-Za-z.-]" "." SWMM_BUILD_TAG "swmmer.${SKBUILD_PROJECT_VERSION_FULL}")
endif()

# SWMM installs runswmm in bin/ and the libraries in lib/, the layout runswmm's RPATH and
# swmmer.run.find_output_lib expect.
add_subdirectory(${SWMM_DIR} ${CMAKE_BINARY_DIR}/swmm-build)
