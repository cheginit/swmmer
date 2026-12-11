# The submodule's solver includes cmake/openmp.cmake on macOS, which builds libomp from
# source and fails under the conda toolchain. Local builds swap in find_package(OpenMP) for
# one locked configure and restore the file; cibuildwheel keeps the upstream build.

# Restore openmp.cmake from git. An sdist has no git, so only a failure in a git tree warns.
function(_swmm_openmp_restore dir)
  execute_process(
    COMMAND git -C ${dir} checkout -- cmake/openmp.cmake
    RESULT_VARIABLE _rc
    ERROR_QUIET)
  if(NOT _rc EQUAL 0 AND EXISTS ${dir}/.git)
    message(WARNING
      "Failed to restore pristine ${dir}/cmake/openmp.cmake (git rc=${_rc}); "
      "the SWMM submodule working tree may be left modified.")
  endif()
endfunction()

# In the source root, so every build tree of this checkout takes the same lock.
set(_SWMM_OPENMP_LOCK "${CMAKE_SOURCE_DIR}/.swmm-openmp.lock")

# Call before add_subdirectory(<swmm>).
function(swmm_engine_openmp_pre dir)
  if(NOT APPLE)
    return()
  endif()
  if(DEFINED ENV{CIBUILDWHEEL})
    # A release build needs no lock; undo any patch a local configure left.
    _swmm_openmp_restore(${dir})
    return()
  endif()
  # Held until _post; without it, a concurrent configure could read the patched file.
  file(LOCK ${_SWMM_OPENMP_LOCK} GUARD PROCESS TIMEOUT 300 RESULT_VARIABLE _lrc)
  if(_lrc AND NOT _lrc STREQUAL "0")
    message(FATAL_ERROR
      "swmm openmp: could not acquire the configure lock within 300s (${_lrc}). "
      "Another macOS configure of this tree may be running; retry once it finishes.")
  endif()
  # Refuse to overwrite a local edit: the restore in _post would discard it too.
  set(_patch "find_package(OpenMP REQUIRED C)\n")
  execute_process(
    COMMAND git -C ${dir} diff --quiet -- cmake/openmp.cmake
    RESULT_VARIABLE _drc
    ERROR_QUIET)
  if(_drc EQUAL 1)
    file(READ ${dir}/cmake/openmp.cmake _current)
    if(NOT _current STREQUAL _patch)
      message(FATAL_ERROR
        "${dir}/cmake/openmp.cmake has local changes, which the macOS build replaces "
        "and then resets from git. Commit or move them first.")
    endif()
  endif()
  file(WRITE ${dir}/cmake/openmp.cmake "${_patch}")
endfunction()

# Call after add_subdirectory(<swmm>): restore the file and release the lock.
function(swmm_engine_openmp_post dir)
  if(NOT (APPLE AND NOT DEFINED ENV{CIBUILDWHEEL}))
    return()
  endif()
  _swmm_openmp_restore(${dir})
  file(LOCK ${_SWMM_OPENMP_LOCK} RELEASE RESULT_VARIABLE _rrc)
endfunction()
