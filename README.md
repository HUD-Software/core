<div align="center">
  <img width="80%" background-color="white" src="https://hud-software.github.io/bande.png" alt="HUD-Software"/>
  <h1>Core</h1>
</div>

**_Table of contents_**

1. [Status](#status)
1. [Description](#description)
<!-- 2. [Targets](#targets)
    1. [core](#core-target)
    2. [core_test](#core_test-target) -->
    
</br>

# Status


# Status

| Category | Status |
| --- | --- |
| **Windows build and test** | [![MSVC](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Windows%20MSVC&label=MSVC&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![Clang-cl](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Windows%20ClangCL&label=Clang-cl&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![MinGW](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Windows%20MinGW&label=MinGW&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![WebAssembly](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Windows%20WASM&label=WebAssembly&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) |
| **Ubuntu build and test** | [![Clang 14](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Ubuntu%20Clang%2014&label=Clang%2014&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![GCC 12](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Ubuntu%20GCC%2012&label=GCC%2012&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![WebAssembly](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Build%20Ubuntu%20WASM&label=WebAssembly&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) |
| **Sanitizer** | [![MSVC](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Sanitize%20Windows%20MSVC&label=MSVC&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![GCC 12](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Sanitize%20Ubuntu%20GCC%2012&label=GCC%2012&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![Clang 14](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Sanitize%20Ubuntu%20Clang%2014&label=Clang%2014&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) |
| **Coverage** | [![Clang 14](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Coverage%20Ubuntu%20Clang%2014&label=Clang%2014&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![GCC 12](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Coverage%20Ubuntu%20GCC%2012&label=GCC%2012&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![Clang-cl](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Coverage%20Windows%20ClangCL&label=Clang-cl&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![MinGW](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=Coverage%20Windows%20MinGW&label=MinGW&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![Codecov](https://img.shields.io/codecov/c/github/HUD-Software/core?label=Codecov&logo=Codecov&logoColor=lightgrey&style=flat-square)](https://app.codecov.io/gh/HUD-Software/core) |
| **Quality** | [![CodeQL](https://img.shields.io/github/actions/workflow/status/HUD-Software/core/ci.yml?branch=main&job=CodeQL&label=CodeQL&logo=C%2B%2B&logoColor=lightgrey&style=flat-square)](https://github.com/HUD-Software/core/actions/workflows/ci.yml) [![Codacy](https://img.shields.io/codacy/grade/8014adeaff854f95b7688b8bed741964?label=Codacy&logo=Codacy&logoColor=lightgrey&style=flat-square)](https://app.codacy.com/gh/HUD-Software/core/) |



</br>

# Description

**Core** is the heart of the HUD engine for [HUD-Software](https://github.com/HUD-Software).

It provides low-level C++ features that are close to the C++ STL implementation:

- **Containers:** vector, pair, tuple, optional, shared_pointer, unique_pointer, etc.
- **Debugging features:** conditional break, debugger attached checker, call stacks, etc.
- **Memory:** dynamic allocations, slicing, constexpr allocations/constructions/destructions, etc.
- **Strings:** UTF-8 strings, ASCII strings, platform-specific strings, etc.

**Core** follows the STL interface but permits making changes and additions to the STL specification to improve productivity, limit bugs, and enhance performance. It focuses on code quality, robustness, and performance.

**Core** follows the [HUD-Software](https://github.com/HUD-Software) project organization:

- The `src` directory contains the source and interface of the `Core`.
  - The `src/core` directory contains the interface of the `Core` library. This is the directory that will be included in C++ user code to use the library.

- The `test` directory contains the source of all tests of the `Core` in `src`. Code coverage checks ensure that `test` covers all `src` code.
<!-- 
## targets

### `core` target

This is the library target. It produce a library called `core` that can be used with the interfaces describes in `src/core` directory.


### `core_test` target

This is the test executable target. It produce a test executable that performs all `core` tests. -->
