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

# Local macOS builds swap the submodule's openmp.cmake for find_package(OpenMP) until
# add_subdirectory has read it; see cmake/swmm_openmp.cmake.
include(${CMAKE_CURRENT_SOURCE_DIR}/cmake/swmm_openmp.cmake)
swmm_engine_openmp_pre(${SWMM_DIR})

# Windows wheels also ship vcomp140.dll, the OpenMP runtime swmm5.dll links, so they run
# without the VC++ redistributable. Set before add_subdirectory, whose scope reads it.
if(WIN32)
  set(CMAKE_INSTALL_OPENMP_LIBRARIES ON)
endif()

# SWMM installs runswmm in bin/ and the libraries in lib/, the layout runswmm's RPATH and
# swmmer.run.find_output_lib expect.
add_subdirectory(${SWMM_DIR} ${CMAKE_BINARY_DIR}/swmm-build)

# find_package(OpenMP) made an imported target, so the build never reads the patch again.
swmm_engine_openmp_post(${SWMM_DIR})

# macOS wheels bundle LLVM libomp: ship its license with them.
if(APPLE)
  install(FILES ${CMAKE_CURRENT_SOURCE_DIR}/licenses/LICENSE-llvm-openmp.txt DESTINATION licenses)
endif()

# Local macOS builds link the env's libomp; install its real file beside the engine
# libraries so the build runs from any env that reuses it.
if(APPLE AND NOT DEFINED ENV{CIBUILDWHEEL} AND OpenMP_libomp_LIBRARY)
  file(REAL_PATH "${OpenMP_libomp_LIBRARY}" _swmm_omp_real)
  get_filename_component(_swmm_omp_name "${OpenMP_libomp_LIBRARY}" NAME)
  install(FILES "${_swmm_omp_real}" DESTINATION lib RENAME "${_swmm_omp_name}")
endif()
