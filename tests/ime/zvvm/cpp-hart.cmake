# Copyright (c) Openchip and Software Technologies, S.L.
# SPDX-License-Identifier: BSD-3-Clause-Clear

# Adds the Zvvm floating-point unit test to a generated C++ hart build
# without changing the generated CMakeLists.txt. Pass this file as
# -DCMAKE_PROJECT_udb_INCLUDE=<path> when configuring the generated tree.
# CMake includes it right after project(udb); the targets are added when the
# top-level CMakeLists.txt has finished, so the hart library, Catch2 and
# SoftFloat exist by then. The test needs the rv64-ime hart.

include_guard(GLOBAL)

set(UDB_ZVVM_DIR "${CMAKE_CURRENT_LIST_DIR}")
get_filename_component(UDB_ZVVM_CFG "${CMAKE_CURRENT_LIST_DIR}/../../../cfgs/rv64-ime.yaml" ABSOLUTE)

function(udb_zvvm_targets)
  if(NOT "rv64-ime" IN_LIST CONFIG_LIST)
    return()
  endif()
  add_executable(test_zvvm_fp
    ${UDB_ZVVM_DIR}/test_zvvm_fp.cpp
    ${CMAKE_SOURCE_DIR}/src/NotificationHandler.cpp
  )
  target_include_directories(test_zvvm_fp PUBLIC ${CMAKE_SOURCE_DIR}/include)
  target_link_libraries(test_zvvm_fp PRIVATE hart Catch2::Catch2WithMain libsoftfloat_static)
  target_compile_definitions(test_zvvm_fp PRIVATE UDB_RV64_IME_CFG="${UDB_ZVVM_CFG}")
  catch_discover_tests(test_zvvm_fp)
endfunction()

cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL udb_zvvm_targets)
