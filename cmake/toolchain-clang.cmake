# Build tp-vita with Clang instead of the VitaSDK's GCC.
#
# THIS FILE CHANGES NOTHING FOR THE DEFAULT BUILD. It is not included anywhere in CMakeLists.txt;
# it takes effect only when you pass it explicitly:
#
#   cmake -S . -B build-clang -DCMAKE_TOOLCHAIN_FILE=cmake/toolchain-clang.cmake
#
# and only for that build tree. `tools/build.sh` and every existing variant (build/, build-dev/,
# build-timing/) keep using arm-vita-eabi-gcc exactly as before.
#
# Read references/clang-rust-and-pgo.md in the vita-port skill before using this. The short version,
# all of it verified against LLVM and the SDK:
#
#   * LLVM HAS NO VITA TARGET. There is no `vita` in llvm/lib/TargetParser/Triple.cpp, the OS enum
#     has PS4/PS5 and no Vita, and clang/lib/Basic/Targets/ARM.cpp has no psp2/vita specialisation.
#     So the triple here is a GENERIC ARMv7-A hard-float triple plus the VitaSDK sysroot -- NOT
#     `armv7-sony-vita-newlibeabihf`, which Clang would parse as an unknown OS and ignore.
#   * `__vita__` is defined by the SDK's GCC and NOT by Clang, so it is defined here by hand.
#     (`__psp2__` is defined by neither; the SDK headers only ever test `defined(__psp2__) ||
#     defined(__vita__)`.)
#   * vita-elf-create / vita-make-fself are still required after the link; nothing in Clang knows
#     how to produce a SELF.
#
# STATUS: this file has not been used to produce a passing build. It encodes what the toolchain
# documentation says must be true; expect the first configure to reveal further differences (the
# GCC-only warning flags in CMakeLists.txt are the known first problem, see the note at the end).

if(NOT DEFINED ENV{VITASDK})
  message(FATAL_ERROR
    "VITASDK is not set. This toolchain file needs the VitaSDK sysroot for headers and libSce*.a "
    "stubs; it does not replace VitaSDK, it only replaces the compiler.")
endif()
set(VITA_SDK "$ENV{VITASDK}")
if(NOT EXISTS "${VITA_SDK}/arm-vita-eabi")
  message(FATAL_ERROR "VITASDK is set to '${VITA_SDK}' but '${VITA_SDK}/arm-vita-eabi' does not exist.")
endif()
set(VITA_SYSROOT "${VITA_SDK}/arm-vita-eabi")

# --- compilers -----------------------------------------------------------------------------------
# Use clang from the CMake cache so `-DCMAKE_C_COMPILER=clang-23` works without editing this file.
if(NOT CMAKE_C_COMPILER)
  set(CMAKE_C_COMPILER clang CACHE FILEPATH "" FORCE)
endif()
if(NOT CMAKE_CXX_COMPILER)
  set(CMAKE_CXX_COMPILER clang++ CACHE FILEPATH "" FORCE)
endif()
if(NOT CMAKE_AR)
  set(CMAKE_AR llvm-ar CACHE FILEPATH "" FORCE)
endif()
if(NOT CMAKE_RANLIB)
  set(CMAKE_RANLIB llvm-ranlib CACHE FILEPATH "" FORCE)
endif()

# --- target --------------------------------------------------------------------------------------
# armv7a-none-eabihf, not a Vita triple: LLVM has no Vita OS and would silently treat the vendor and
# environment as unknown. -mthumb matches the SDK's GCC default, so both compilers produce the same
# instruction set and a mixed object set is not a hazard.
set(TPV_CLANG_TRIPLE "armv7a-none-eabihf" CACHE STRING "Triple handed to Clang (generic ARMv7-A)")
set(TPV_CLANG_CPU    "cortex-a9"          CACHE STRING "CPU for Clang")
set(TPV_CLANG_FPU    "neon"               CACHE STRING "FPU for Clang")

set(CMAKE_SYSROOT "${VITA_SYSROOT}")
set(CMAKE_C_FLAGS_INIT   "--target=${TPV_CLANG_TRIPLE} --sysroot=${VITA_SYSROOT}")
set(CMAKE_CXX_FLAGS_INIT "--target=${TPV_CLANG_TRIPLE} --sysroot=${VITA_SYSROOT}")
set(CMAKE_EXE_LINKER_FLAGS_INIT "--target=${TPV_CLANG_TRIPLE} --sysroot=${VITA_SYSROOT}")

# Cross-compiling: never try to run a target binary during configure.
set(CMAKE_SYSTEM_NAME Generic)
set(CMAKE_SYSTEM_PROCESSOR armv7-a)
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)

# --- flags this port already needs, spelled the way Clang understands them ------------------------
# -fno-short-enums and -fsigned-char are the same names in both compilers and are set by
# CMakeLists.txt, so they are not repeated here. What DOES differ: Clang has no -Wno-multichar
# (it is -Wno-four-char-constants), and -Wno-template-body / -Wno-psabi are GCC spellings. That is
# the first thing the first configure will fail on; fix it in CMakeLists.txt with a generator
# expression on the compiler ID rather than by weakening the flags for everyone.
set(TPV_CLANG_EXTRA_FLAGS
  -D__vita__=1
  -mcpu=${TPV_CLANG_CPU}
  -mfpu=${TPV_CLANG_FPU}
  -mfloat-abi=hard
  -mthumb
  CACHE STRING "Extra flags for the Clang build only")
separate_arguments(TPV_CLANG_EXTRA_FLAGS_LIST NATIVE_COMMAND "${TPV_CLANG_EXTRA_FLAGS}")
add_compile_options(${TPV_CLANG_EXTRA_FLAGS_LIST})

# GNU ld through the GCC driver, as rustc's Vita target spec does (LinkerFlavor::Gnu(Cc::Yes,
# Lld::No)). lld is not used by any shipping Vita route and has not been tested here.
set(TPV_CLANG_LINKER "bfd" CACHE STRING "Linker: bfd (GNU ld, as shipped) or lld (untested)")
add_link_options(-fuse-ld=${TPV_CLANG_LINKER} -Wl,-q)

message(STATUS "tp-vita: CLANG toolchain -- target ${TPV_CLANG_TRIPLE}, sysroot ${VITA_SYSROOT}")
message(STATUS "tp-vita: this build has NOT been validated; the GCC-only warning flags in "
               "CMakeLists.txt are the known first failure. See references/clang-rust-and-pgo.md.")
