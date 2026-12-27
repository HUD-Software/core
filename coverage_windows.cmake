
if(NOT WIN32)
    message(FATAL_ERROR "Windows coverage.cmake should not be used if not Windows OS")
endif()

message("Enable GCC coverage")

# =============================================================
# MinGW shared grcov configuration
# =============================================================

if(MINGW AND CMAKE_CXX_COMPILER_ID STREQUAL "GNU")

    message("Configure MinGW coverage")

    set(GRCOV_DIR "${CMAKE_BINARY_DIR}/tools/grcov")
    set(GRCOV_EXE "${GRCOV_DIR}/grcov.exe")
    set(GRCOV_ZIP "${GRCOV_DIR}/grcov.zip")

    if(NOT TARGET grcov_tool)

        add_custom_command(
            OUTPUT "${GRCOV_EXE}"

            COMMAND ${CMAKE_COMMAND} -E make_directory
                    "${GRCOV_DIR}"

            COMMAND Powershell.exe
                    -NoProfile
                    -ExecutionPolicy Bypass
                    -Command
                    "Invoke-WebRequest -Uri 'https://github.com/mozilla/grcov/releases/latest/download/grcov-x86_64-pc-windows-msvc.zip' -OutFile '${GRCOV_ZIP}'; Expand-Archive -Path '${GRCOV_ZIP}' -DestinationPath '${GRCOV_DIR}' -Force"

            COMMENT "Download and extract grcov..."
            VERBATIM
        )

        add_custom_target(
            grcov_tool
            DEPENDS "${GRCOV_EXE}"
        )

    endif()

endif()


# =============================================================
# Coverage configuration
# =============================================================

function(enable_windows_coverage project_name lib_name)

    # =========================================================
    # Clang-cl
    # =========================================================

    if(CMAKE_CXX_COMPILER_ID STREQUAL "Clang")

        message("Enable MSVC coverage with Clang-cl")

        # Disable compiler batching to fix a clang-cl bug
        # See:
        # https://developercommunity.visualstudio.com/t/Clang-cl---coverage-option-create-gcno-w/10253777

        set_property(TARGET ${project_name}
                     PROPERTY VS_NO_COMPILE_BATCHING ON)

        set_property(TARGET ${lib_name}
                     PROPERTY VS_NO_COMPILE_BATCHING ON)

        target_compile_options(${project_name} PRIVATE --coverage)
        target_compile_options(${lib_name} PRIVATE --coverage)

        # Add Clang library path

        get_filename_component(
            CMAKE_CXX_COMPILER_PATH
            ${CMAKE_CXX_COMPILER}
            DIRECTORY
        )

        target_link_directories(
            ${project_name}
            PRIVATE
            "${CMAKE_CXX_COMPILER_PATH}\\..\\lib\\clang\\${CMAKE_CXX_COMPILER_VERSION}\\lib\\windows\\"
        )

        # Need to link manually LLVM Bug 40877
        # https://bugs.llvm.org/show_bug.cgi?id=40877

        target_link_libraries(
            ${project_name}
            PRIVATE
            "clang_rt.profile-x86_64.lib"
        )

        # Download grcov

        set(CLANG_GRCOV_DIR "${CMAKE_BINARY_DIR}/tools/grcov")
        set(CLANG_GRCOV_EXE "${CLANG_GRCOV_DIR}/grcov.exe")
        set(CLANG_GRCOV_ZIP "${CLANG_GRCOV_DIR}/grcov.zip")

        if(NOT TARGET clang_grcov_tool)

            add_custom_command(
                OUTPUT "${CLANG_GRCOV_EXE}"

                COMMAND ${CMAKE_COMMAND} -E make_directory
                        "${CLANG_GRCOV_DIR}"

                COMMAND Powershell.exe
                        -NoProfile
                        -ExecutionPolicy Bypass
                        -Command
                        "Invoke-WebRequest -Uri 'https://github.com/mozilla/grcov/releases/latest/download/grcov-x86_64-pc-windows-msvc.zip' -OutFile '${CLANG_GRCOV_ZIP}'; Expand-Archive -Path '${CLANG_GRCOV_ZIP}' -DestinationPath '${CLANG_GRCOV_DIR}' -Force"

                COMMENT "Download and extract grcov..."
                VERBATIM
            )

            add_custom_target(
                clang_grcov_tool
                DEPENDS "${CLANG_GRCOV_EXE}"
            )

        endif()

        add_dependencies(${project_name} clang_grcov_tool)

        # Execute tests

        add_custom_command(
            TARGET ${project_name}
            POST_BUILD

            COMMAND echo "Start coverage..."
            COMMAND "$<TARGET_FILE:${project_name}>"

            VERBATIM
        )

        # Generate reports

        add_custom_command(
            TARGET ${project_name}
            POST_BUILD

            COMMAND echo "Generate HTML report..."

            COMMAND "${CLANG_GRCOV_EXE}"
                    --llvm
                    -t html
                    -b ./${VS_CONFIG}/
                    -s ./../../
                    --llvm-path ${CMAKE_CXX_COMPILER_PATH}
                    --branch
                    --keep-only "src/*"
                    --keep-only "interface/*"
                    --excl-start "^.*LCOV_EXCL_START.*"
                    --excl-stop "^.*LCOV_EXCL_STOP.*"
                    --excl-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_LINE.*)\""
                    --excl-br-start "^.*LCOV_EXCL_START.*"
                    --excl-br-stop "^.*LCOV_EXCL_STOP.*"
                    --excl-br-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_BR_LINE.*)\""
                    -o windows.clang
                    ..

            VERBATIM
        )

        file(REMOVE coverage.windows.clang.lcov.info)

        add_custom_command(
            TARGET ${project_name}
            POST_BUILD

            COMMAND echo "Generate LCOV report..."

            COMMAND "${CLANG_GRCOV_EXE}"
                    --llvm
                    -t lcov
                    -b ./${VS_CONFIG}/
                    -s ./../../
                    --llvm-path ${CMAKE_CXX_COMPILER_PATH}
                    --branch
                    --keep-only "src/*"
                    --keep-only "interface/*"
                    --excl-start "^.*LCOV_EXCL_START.*"
                    --excl-stop "^.*LCOV_EXCL_STOP.*"
                    --excl-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_LINE.*)\""
                    --excl-br-start "^.*LCOV_EXCL_START.*"
                    --excl-br-stop "^.*LCOV_EXCL_STOP.*"
                    --excl-br-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_BR_LINE.*)\""
                    -o coverage.windows.clang.lcov.info
                    ..

            VERBATIM
        )

    # =========================================================
    # MSVC
    # =========================================================

    elseif(MSVC)

        set(
            MSVC_CODECOVERAGE_CONSOLE_PATH
            "C:\\Program Files\\Microsoft Visual Studio\\2022\\Enterprise\\Common7\\IDE\\Extensions\\Microsoft\\CodeCoverage.Console\\Microsoft.CodeCoverage.Console.exe"
            CACHE STRING
            "Path to Microsoft.CodeCoverage.Console.exe"
        )

        find_program(
            MSVC_CODECOVERAGE_CONSOLE_EXE
            NAMES Microsoft.CodeCoverage.Console.exe
            PATHS "${MSVC_CODECOVERAGE_CONSOLE_PATH}"
            NO_DEFAULT_PATH
        )

        if(NOT MSVC_CODECOVERAGE_CONSOLE_EXE)
            message(FATAL_ERROR
                "Code coverage on Windows needs Microsoft.CodeCoverage.Console.exe available in Visual Studio 2022 17.3 Enterprise Edition"
            )
        endif()

        message("Enable MSVC coverage with Microsoft.CodeCoverage.Console.exe")

        target_link_options(${project_name} PRIVATE /PROFILE)

        add_custom_command(
            TARGET ${project_name}
            POST_BUILD

            COMMAND echo "Instrument ${project_name}.exe"

            COMMAND ${MSVC_CODECOVERAGE_CONSOLE_EXE}
                    instrument
                    "$<TARGET_FILE:${project_name}>"
                    --settings ../../coverage.runsettings

            VERBATIM
        )

        add_custom_command(
            TARGET ${project_name}
            POST_BUILD

            COMMAND echo "Collect ${project_name}.exe"

            COMMAND ${MSVC_CODECOVERAGE_CONSOLE_EXE}
                    collect
                    "$<TARGET_FILE:${project_name}>"
                    --output ${VS_CONFIG}/coverage.windows.msvc.cobertura
                    --output-format cobertura
                    --settings ../../coverage.runsettings

            VERBATIM
        )

    # =========================================================
    # MinGW
    # =========================================================

    elseif(MINGW)

        if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")

            message("Enable GCC coverage")

            target_compile_options(${project_name} PRIVATE --coverage)
            target_link_options(${project_name} PRIVATE --coverage)
            target_compile_options(${lib_name} PRIVATE --coverage)

            # Ensure grcov is available

            add_dependencies(${project_name} grcov_tool)

            # Execute test executable after build

            add_custom_command(
                TARGET ${project_name}
                POST_BUILD

                COMMAND echo "Start coverage: ${project_name}"

                COMMAND "$<TARGET_FILE:${project_name}>"

                COMMENT "Execute ${project_name} for coverage..."

                VERBATIM
            )

            # Create coverage report target only once

            if(NOT TARGET windows_mingw_coverage_report)

                add_custom_target(
                    windows_mingw_coverage_report ALL

                    COMMAND echo "Generate HTML report..."

                    COMMAND "${GRCOV_EXE}"
                            -t html
                            -b .
                            -s ./../../
                            --llvm-path /usr/bin/
                            --keep-only "src/*"
                            --keep-only "interface/*"
                            --excl-start "^.*LCOV_EXCL_START.*"
                            --excl-stop "^.*LCOV_EXCL_STOP.*"
                            --excl-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_LINE.*)\""
                            --excl-br-start "^.*LCOV_EXCL_START.*"
                            --excl-br-stop "^.*LCOV_EXCL_STOP.*"
                            --excl-br-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_BR_LINE.*)\""
                            -o windows.mingw
                            ..

                    COMMAND echo "Generate LCOV report..."

                    COMMAND "${GRCOV_EXE}"
                            -t lcov
                            -b .
                            -s ./../../
                            --llvm-path /usr/bin/
                            --keep-only "src/*"
                            --keep-only "interface/*"
                            --excl-start "^.*LCOV_EXCL_START.*"
                            --excl-stop "^.*LCOV_EXCL_STOP.*"
                            --excl-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_LINE.*)\""
                            --excl-br-start "^.*LCOV_EXCL_START.*"
                            --excl-br-stop "^.*LCOV_EXCL_STOP.*"
                            --excl-br-line "\"(\\s*^.*GTEST_TEST\\.*)|(^.*LCOV_EXCL_BR_LINE.*)\""
                            -o coverage.windows.mingw.lcov.info
                            ..

                    COMMENT "Generate MinGW coverage reports..."

                    WORKING_DIRECTORY "${CMAKE_BINARY_DIR}"

                    VERBATIM
                )

            endif()

            # All test targets are dependencies of the report target.
            # CMake waits for all tests before generating reports.

            add_dependencies(
                windows_mingw_coverage_report
                ${project_name}
            )

        else()

            message(FATAL_ERROR "Unsupported compiler for MinGW")

        endif()

    else()

        message(STATUS "Unsupported compiler")

    endif()

endfunction()
