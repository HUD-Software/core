# test/CMakeLists.txt : one executable per test .cpp file

# Limit simultaneous links to avoid OOM (only honored by Ninja generators)
set_property(GLOBAL APPEND PROPERTY JOB_POOLS link_pool=2)
set(CMAKE_JOB_POOL_LINK link_pool)

include(FetchContent)
set(BUILD_GTEST ON CACHE BOOL "" FORCE)
set(BUILD_GMOCK OFF CACHE BOOL "" FORCE)
FetchContent_Declare(google_test GIT_REPOSITORY https://github.com/google/googletest.git GIT_TAG v1.17.0)
FetchContent_Declare(slice_by_8 GIT_REPOSITORY https://github.com/HUD-Software/slice-by-8.git GIT_TAG main)
FetchContent_Declare(cityhash GIT_REPOSITORY https://github.com/HUD-Software/cityhash.git GIT_TAG main)
FetchContent_MakeAvailable(google_test slice_by_8 cityhash)
set_target_properties(gtest PROPERTIES CXX_STANDARD 20)

# Options shared by every test target
add_library(test_options INTERFACE)
target_link_libraries(test_options INTERFACE ${lib_name} gtest slice_by_8 cityhash)

if(MSVC)
	target_compile_options(test_options INTERFACE /Zc:__cplusplus /bigobj /permissive- /EHsc /utf-8 /arch:AVX2)
	target_compile_definitions(${lib_name} PRIVATE __SSE__ __SSE2__ __SSSE3__ __SSE4_1__ __SSE4_2__ __AVX__ __AVX2__)
elseif(EMSCRIPTEN)
	target_compile_options(test_options INTERFACE -finput-charset=UTF-8 -fexec-charset=UTF-8 -msse4.2 -msimd128)
	target_link_options(test_options INTERFACE $<$<OR:$<CONFIG:Debug>,$<CONFIG:RelWithDebInfo>>:-sASSERTIONS> "-sENVIRONMENT=[\"web\",\"node\"]" -sABORTING_MALLOC=0 -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=134217728)
elseif(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
	if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU" AND CMAKE_CXX_COMPILER_VERSION VERSION_LESS 12)
		message(FATAL_ERROR "GCC >= 12 required, but found ${CMAKE_CXX_COMPILER_VERSION}")
	endif()
	target_compile_options(test_options INTERFACE -finput-charset=UTF-8 -fexec-charset=UTF-8 -msse4.2)
else()
	message(FATAL_ERROR "Unknown compiler")
endif()

target_compile_definitions(test_options INTERFACE
	_HAS_EXCEPTIONS=0 _CRT_SECURE_NO_WARNINGS _UNICODE UNICODE
	HD_ABORT_ON_ASSERT HD_GLOBAL_NAMESPACE_TYPES
	GTEST_DONT_DEFINE_TEST=1
	GTEST_DONT_DEFINE_ASSERT_TRUE=1 GTEST_DONT_DEFINE_ASSERT_FALSE=1
	GTEST_DONT_DEFINE_ASSERT_EQ=1 GTEST_DONT_DEFINE_ASSERT_NE=1
	GTEST_DONT_DEFINE_ASSERT_LE=1 GTEST_DONT_DEFINE_ASSERT_LT=1
	GTEST_DONT_DEFINE_ASSERT_GE=1 GTEST_DONT_DEFINE_ASSERT_GT=1
	$<$<CONFIG:Debug>:HD_DEBUG>
	$<$<CONFIG:Release,MinSizeRel>:HD_RELEASE>
	$<$<CONFIG:RelWithDebInfo>:HD_DEBUGOPTIMIZED>
)

get_target_property(core_type ${lib_name} TYPE)
if(core_type STREQUAL SHARED_LIBRARY)
	target_compile_definitions(test_options INTERFACE HD_CORE_DLL_IMPORT)
endif()

function(set_test_standard target)
	set_target_properties(${target} PROPERTIES CXX_STANDARD 23 CXX_STANDARD_REQUIRED YES CXX_EXTENSIONS OFF)
endfunction()

# The precompiled header is built once by test_pch, which is never linked:
# linking it too would give MSVC the same cmake_pch.obj twice (LNK4042).
set(pch_cpp "${CMAKE_CURRENT_BINARY_DIR}/pch_owner.cpp")
file(CONFIGURE OUTPUT "${pch_cpp}" CONTENT "")
add_library(test_pch OBJECT "${pch_cpp}")
target_link_libraries(test_pch PRIVATE test_options)
set_test_standard(test_pch)
target_precompile_headers(test_pch PRIVATE precompiled.h)

# main() is added to every executable. Helper .cpp files shared by tests go here too.
set(main_cpp "${CMAKE_CURRENT_SOURCE_DIR}/main.cpp")
if(EXISTS "${main_cpp}")
	set(common_sources "${main_cpp}")
else()
	set(common_sources "")
	target_link_libraries(test_options INTERFACE gtest_main)
endif()

if(SANITIZER)
	include(${CMAKE_CURRENT_LIST_DIR}/../sanitizer.cmake)
	enable_sanitizer(test_pch ${lib_name})
endif()
if(COVERAGE)
	include(${CMAKE_CURRENT_LIST_DIR}/../coverage.cmake)
endif()

file(GLOB_RECURSE test_sources CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
list(REMOVE_ITEM test_sources "${main_cpp}")

foreach(source IN LISTS test_sources)
	# test/containers/array.cpp -> test_containers_array
	file(RELATIVE_PATH name "${CMAKE_CURRENT_SOURCE_DIR}" "${source}")
	string(REGEX REPLACE "\\.cpp$" "" name "${name}")
	string(MAKE_C_IDENTIFIER "test_${name}" name)

	add_executable(${name} "${source}" ${common_sources})
	target_link_libraries(${name} PRIVATE test_options)
	set_test_standard(${name})
	target_precompile_headers(${name} REUSE_FROM test_pch)

	if(core_type STREQUAL SHARED_LIBRARY)
		add_custom_command(TARGET ${name} POST_BUILD COMMAND ${CMAKE_COMMAND} -E copy_if_different $<TARGET_FILE:${lib_name}> $<TARGET_FILE_DIR:${name}>)
	endif()

	set(arguments --gtest_output=xml:${name}_report.xml --gtest_break_on_failure)
	if(EMSCRIPTEN)
		set_target_properties(${name} PROPERTIES SUFFIX ".js")
		add_test(NAME ${name} COMMAND node ${name}.js ${arguments})
	else()
		add_test(NAME ${name} COMMAND ${name} ${arguments})
	endif()

	if(SANITIZER)
		enable_sanitizer(${name} ${lib_name})
	endif()
	if(COVERAGE)
		enable_coverage(${name} ${lib_name})
	endif()
endforeach()