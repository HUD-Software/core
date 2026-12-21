#!/usr/bin/env python3
"""Run the steps of the former GitHub workflows, locally or in CI.

Usage: python kiss.py <task> <os> <compiler> [--dry-run] [--no-setup] [--clean] [--rebuild] [--keep-going]
                      [--no-test] [--test-file <path>]
                      [--config debug|release]   (build only)

       python kiss.py clear [<os> [<compiler>]] [--dry-run]

Build tree: target/<os>-<compiler>/<task>/  (build-debug or build-release)
Artifacts:  release/<os>-<compiler>/<config>/
"""
import argparse
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import urllib.request
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Both are set in main(), relative to ROOT.
BUILD = Path()
RELEASE = Path()
EMSDK = ROOT / "emsdk"
WINDOWS = os.name == "nt"
MSYS_BIN = r"C:\msys64\ucrt64\bin"
DRY_RUN = False
NO_TEST = False  # Compile only, set by --no-test.
TEST_FILE = None  # Build only the test of this source file, set by --test-file.
KEEP_GOING = False  # Do not stop at the first error, set by --keep-going.
REBUILD = False  # Recompile everything, set by --rebuild.
CONFIG = "Release"  # Configuration of the build task, set by --config.

COMPILERS = {
    "clang14": ("/usr/bin/clang-14", "/usr/bin/clang++-14"),
    "gcc12": ("/usr/bin/gcc-12", "/usr/bin/g++-12"),
    "mingw": ("x86_64-w64-mingw32-gcc.exe", "x86_64-w64-mingw32-g++.exe"),
}

SUPPORTED = {
    "build": {"ubuntu": ["clang14", "gcc12", "wasm"],
              "windows": ["msvc", "clangcl", "mingw", "wasm"]},
    "sanitize": {"ubuntu": ["clang14", "gcc12"], "windows": ["msvc"]},
    "coverage": {"ubuntu": ["clang14", "gcc12"],
                 "windows": ["clangcl", "mingw"]},
    "codeql": {"windows": ["msvc"]},
}


def run(*command):
    command = [str(part) for part in command]
    print("> " + subprocess.list2cmdline(command), flush=True)
    if DRY_RUN:
        return
    program = shutil.which(command[0])
    if program is None:
        sys.exit(f"error: '{command[0]}' not found in PATH")
    result = subprocess.run([program, *command[1:]], cwd=ROOT)
    if result.returncode != 0:
        sys.exit(result.returncode)


def remove_tree(path):
    """Delete a directory, including read-only files and long Windows paths."""
    if not path.exists():
        return

    def retry(function, failed_path, _error):
        # Git marks its object files read-only: make writable and try again.
        os.chmod(failed_path, stat.S_IWRITE)
        function(failed_path)

    # The \\?\\ prefix lifts the 260 characters limit (frequent under _deps).
    target = "\\\\?\\" + str(path.resolve()) if WINDOWS else path
    handler = "onexc" if sys.version_info >= (3, 12) else "onerror"
    try:
        shutil.rmtree(target, **{handler: retry})
    except OSError as error:
        sys.exit(f"error: cannot delete {path}: {error}\n"
                 "Close the programs using it (Visual Studio, IDE, terminal).")


# --- Setup -----------------------------------------------------------------

def setup_mingw():
    run(r"C:\msys64\usr\bin\pacman.exe", "-S", "--needed", "--noconfirm",
        "base-devel", "mingw-w64-ucrt-x86_64-toolchain")


def setup_emsdk():
    if not EMSDK.exists():
        run("git", "clone", "https://github.com/emscripten-core/emsdk.git")
    else:
        run("git", "-C", "emsdk", "pull")
    tool = EMSDK / ("emsdk.bat" if WINDOWS else "emsdk")
    run(tool, "install", "latest")
    run(tool, "activate", "latest")


def load_emsdk_env():
    """Import the variables of emsdk_env into the current process."""
    if DRY_RUN:
        return
    if WINDOWS:
        command = f'call "{EMSDK / "emsdk_env.bat"}" >nul 2>&1 && set'
        output = subprocess.check_output(command, shell=True, text=True)
        lines = output.splitlines()
    else:
        command = f'source "{EMSDK / "emsdk_env.sh"}" >/dev/null 2>&1 && env -0'
        output = subprocess.check_output(["bash", "-c", command], text=True)
        lines = output.split("\0")
    for line in lines:
        key, separator, value = line.partition("=")
        if key and separator:
            os.environ[key] = value


def load_msvc_env(compiler):
    """Import the variables of a Visual Studio 2022 x64 prompt (needed by Ninja)."""
    if DRY_RUN:
        return
    program_files = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    vswhere = Path(program_files) / "Microsoft Visual Studio/Installer/vswhere.exe"
    install = subprocess.check_output(
        [str(vswhere), "-latest", "-products", "*", "-version", "[17.0,18.0)",
         "-property", "installationPath"], text=True, errors="replace").strip()
    if not install:
        sys.exit("error: Visual Studio 2022 not found")
    script = Path(install) / "VC/Auxiliary/Build/vcvars64.bat"
    output = subprocess.check_output(
        f'call "{script}" >nul 2>&1 && set', shell=True, text=True, errors="replace")
    for line in output.splitlines():
        key, separator, value = line.partition("=")
        if key and separator:
            os.environ[key] = value
    if compiler == "clangcl":
        llvm = Path(install) / "VC/Tools/Llvm/x64/bin"
        os.environ["PATH"] = str(llvm) + os.pathsep + os.environ["PATH"]


def setup(task, system, compiler, install):
    if compiler in ("msvc", "clangcl"):
        load_msvc_env(compiler)
    if compiler == "mingw" or (system, compiler) == ("windows", "wasm"):
        if install:
            setup_mingw()
        os.environ["PATH"] = MSYS_BIN + os.pathsep + os.environ["PATH"]
    if compiler == "wasm":
        if install:
            setup_emsdk()
        load_emsdk_env()
    if install and system == "ubuntu":
        if compiler == "clang14" and task in ("sanitize", "coverage"):
            run("sudo", "apt-get", "install", "llvm", "-y")
        if compiler == "gcc12" and task == "coverage":
            run("sudo", "ln", "-fs", "/usr/bin/gcov-12", "/usr/bin/gcov")


# --- CMake -----------------------------------------------------------------

def configure(system, compiler, config, *options):
    command = ["cmake", "--no-warn-unused-cli",
               "-DCMAKE_EXPORT_COMPILE_COMMANDS:BOOL=TRUE",
               "-S", ".", "-B", BUILD.as_posix(), *options]

    if compiler in ("msvc", "clangcl"):
        # Ninja writes compile_commands.json, the Visual Studio generator does not.
        # Multi-Config keeps the test/<config>/ output folders.
        cl = "cl" if compiler == "msvc" else "clang-cl"
        command += ["-G", "Ninja Multi-Config",
                    f"-DCMAKE_CONFIGURATION_TYPES:STRING={config}",
                    f"-DCMAKE_C_COMPILER:STRING={cl}",
                    f"-DCMAKE_CXX_COMPILER:STRING={cl}"]
    else:
        command.append(f"-DCMAKE_BUILD_TYPE:STRING={config}")
        if compiler == "wasm":
            emcmake = "emcmake.bat" if WINDOWS else "emcmake"
            command.insert(0, emcmake)
        else:
            c, cxx = COMPILERS[compiler]
            generator = "MinGW Makefiles" if system == "windows" else "Unix Makefiles"
            command += [f"-DCMAKE_C_COMPILER:FILEPATH={c}",
                        f"-DCMAKE_CXX_COMPILER:FILEPATH={cxx}",
                        "-G", generator]
    run(*command)

    # A fixed location for the editor: it follows the last configured build.
    database = ROOT / BUILD / "compile_commands.json"
    if not DRY_RUN and database.exists():
        shutil.copy2(database, ROOT / "target" / database.name)


def build_command(compiler, config):
    command = ["cmake", "--build", BUILD.as_posix(), "--config", config]
    # wasm and mingw were built sequentially in the original workflows.
    if compiler not in ("wasm", "mingw"):
        # A bare --parallel means unlimited jobs with make: risk of OOM.
        command += ["--parallel", str(os.cpu_count() or 4)]
    if REBUILD:
        command.append("--clean-first")
    return command


# --- Compilation -----------------------------------------------------------

# MSVC, MSBuild and linker codes, GCC/Clang diagnostics, CMake errors.
ERROR_LINE = re.compile(
    r"\bfatal error\b|\berror [A-Z]{1,5}\d+\b|: error:|\berror ?: |CMake Error")
GRACE_SECONDS = 2  # Lets the compiler print the context of the first error.


def kill_tree(process):
    """Stop the build tool and all the compilers it started."""
    if process.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                       capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def decode(line):
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:
        return line.decode("cp850", errors="replace")  # French Windows console.


def compile_project(compiler, command):
    """Run the build, stop at the first error and report the errors."""
    if KEEP_GOING:
        ninja = compiler in ("msvc", "clangcl")
        command = [*command, "--", *(["-k", "0"] if ninja else ["-k"])]
    print("> " + subprocess.list2cmdline(command), flush=True)
    if DRY_RUN:
        return
    program = shutil.which(command[0])
    if program is None:
        sys.exit(f"error: '{command[0]}' not found in PATH")

    # No leftover MSBuild processes holding files after a stopped build.
    environment = dict(os.environ, MSBUILDDISABLENODEREUSE="1")
    process = subprocess.Popen(
        [program, *command[1:]], cwd=ROOT, env=environment,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        start_new_session=not WINDOWS)
    errors = {}  # message -> first project reporting it, in order
    timer = None
    try:
        for raw in process.stdout:
            sys.stdout.buffer.write(raw)
            sys.stdout.buffer.flush()
            line = decode(raw).strip()
            if not ERROR_LINE.search(line):
                continue
            # MSBuild appends "[path/to/project.vcxproj]" to each diagnostic.
            message, _, project = line.partition(" [")
            errors.setdefault(message, Path(project.rstrip("]")).stem)
            if not KEEP_GOING and timer is None:
                timer = threading.Timer(GRACE_SECONDS, kill_tree, [process])
                timer.start()
        process.wait()
    finally:
        if timer:
            timer.cancel()
        kill_tree(process)  # Only acts if still running, e.g. on Ctrl+C.

    if process.returncode == 0 and timer is None:
        return
    report = [f"{message}  ({project})" if project else message
              for message, project in errors.items()]
    log = ROOT / BUILD / "build_errors.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("\n".join(report) + "\n", encoding="utf-8")

    sys.stdout.flush()
    print("\n========== BUILD FAILED ==========")
    if not report:
        print("No error line recognized, see the output above.")
    for number, entry in enumerate(report, 1):
        print(f"{number:>3}. {entry}")
    if timer:
        print("Stopped at the first error. Use --keep-going to see them all.")
    print(f"Saved in {log}")
    print("==================================")
    sys.exit(process.returncode or 1)


# --- Packaging and coverage ------------------------------------------------

def copy(source, destination):
    print(f"> copy {source} -> {destination}")
    if DRY_RUN:
        return
    if source.is_dir():
        shutil.copytree(source, destination, dirs_exist_ok=True)
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def package(compiler):
    """Gather the artifacts in ./release."""
    if not DRY_RUN:
        remove_tree(ROOT / RELEASE)
        (ROOT / RELEASE).mkdir(parents=True)
    test = ROOT / BUILD / "test"
    source = ROOT / BUILD / "src"
    release = ROOT / RELEASE

    copy(ROOT / "interface" / "core", release / "core")
    # One test executable and one report per test source file.
    for report in sorted(test.glob("test_*_report.xml")):
        copy(report, release / report.name)

    if compiler in ("msvc", "clangcl"):
        copy(test / CONFIG, release)
        copy(source / CONFIG, release)
        return

    suffixes = {"mingw": [".exe"], "wasm": [".js", ".wasm"]}.get(compiler, [""])
    for binary in sorted(test.glob("test_*")):
        if binary.is_file() and binary.suffix in suffixes:
            copy(binary, release / binary.name)
    for library in sorted(source.rglob("*.a")):
        copy(library, release / library.name)


def upload_coverage(system, compiler):
    token = os.environ.get("CODECOV_TOKEN")
    if not token:
        print("CODECOV_TOKEN not set: coverage upload skipped")
        return
    name = "codecov.exe" if WINDOWS else "codecov"
    uploader = ROOT / BUILD / name
    url = f"https://uploader.codecov.io/latest/{'windows' if WINDOWS else 'linux'}/{name}"
    flavor = {"clang14": "clang", "gcc12": "gcc", "clangcl": "clang"}.get(compiler, compiler)
    platform = "linux" if system == "ubuntu" else "windows"
    report = ROOT / BUILD / "test" / f"coverage.{platform}.{flavor}.lcov.info"

    print(f"> download {url}")
    print(f"> {name} -f {report} -t ***")
    if DRY_RUN:
        return
    urllib.request.urlretrieve(url, uploader)
    uploader.chmod(0o755)
    # Not using run(): it would print the token.
    result = subprocess.run([str(uploader), "-f", str(report), "-t", token], cwd=ROOT)
    if result.returncode != 0:
        sys.exit(result.returncode)


# --- Tests -----------------------------------------------------------------

def run_tests(*command):
    """Run ctest without stopping on failure, so that a summary can be shown."""
    junit = ROOT / BUILD / "ctest_report.xml"
    command = [*command, "--output-junit", str(junit)]
    print("> " + subprocess.list2cmdline(command), flush=True)
    if DRY_RUN:
        return 0
    # Remove the previous reports: a crashed test must not look successful.
    for old in [junit, *(ROOT / BUILD / "test").glob("test_*_report.xml")]:
        old.unlink(missing_ok=True)
    program = shutil.which(command[0])
    if program is None:
        sys.exit(f"error: '{command[0]}' not found in PATH")
    return subprocess.run([program, *command[1:]], cwd=ROOT).returncode


def read_xml(path):
    try:
        return ElementTree.parse(path).getroot()
    except (OSError, ElementTree.ParseError):
        return None


# First line of a Google Test failure: "file(9): error: ..." or "file:9: Failure".
FAILURE_LINE = re.compile(r"(\(\d+\): error:|:\d+: Failure)")
DETAIL_LINES = 15


def crash_details(executable):
    """Extract the running test and its failure from the output of ctest."""
    output = (executable.findtext("system-out") or "").splitlines()
    test, start = None, 0
    for index, line in enumerate(output):
        if line.startswith("[ RUN "):
            test, start = line.split("]", 1)[1].strip(), index + 1
        elif line.startswith("[       OK ]"):
            test, start = None, index + 1
    output = output[start:]
    first = next((i for i, line in enumerate(output)
                  if FAILURE_LINE.search(line)), None)
    if first is None:
        lines = output[-DETAIL_LINES:]  # No assertion: show the last output.
    else:
        lines = output[first:first + DETAIL_LINES]
    failure = executable.find("failure")
    if failure is not None and failure.get("message"):
        lines = [*lines, f"(process result: {failure.get('message')})"]
    return test, lines


def describe(title, lines):
    return "\n".join([title, *(f"      {line}" for line in lines if line.strip())])


def print_summary(exit_code):
    """Print one report for all the test executables."""
    if DRY_RUN:
        return
    ctest = read_xml(ROOT / BUILD / "ctest_report.xml")
    executables = [] if ctest is None else list(ctest.iter("testcase"))
    total = failed = disabled = 0
    problems = []
    for executable in executables:
        name = executable.get("name")
        status = executable.get("status")
        if status == "disabled":
            continue
        report = read_xml(ROOT / BUILD / "test" / f"{name}_report.xml")
        if report is None:
            if status != "run":
                test, lines = crash_details(executable)
                title = f"{name}: {test or 'no test running'} (stopped)"
                problems.append(describe(title, lines))
            continue
        total += int(report.get("tests", 0))
        disabled += int(report.get("disabled", 0))
        failures = []
        for case in report.iter("testcase"):
            found = [*case.findall("failure"), *case.findall("error")]
            if found:
                lines = [line for item in found for line in
                         item.get("message", "").splitlines()[:DETAIL_LINES]]
                title = f"{case.get('classname')}.{case.get('name')}"
                failures.append(describe(title, lines))
        failed += len(failures)
        problems += [f"{name}: {failure}" for failure in failures]
        if status != "run" and not failures:
            problems.append(f"{name}: failed outside of a test")

    ok = exit_code == 0 and bool(executables) and not problems
    print("\n========== TEST SUMMARY ==========")
    print(f"Executables : {len(executables)}")
    print(f"Tests       : {total - failed - disabled} passed, "
          f"{failed} failed, {disabled} disabled")
    for problem in problems:
        print(f"  FAILED  {problem}")
    print("RESULT      : " + ("ALL TESTS PASSED" if ok else "FAILURE"))
    if problems:
        log = ROOT / BUILD / "test_errors.log"
        log.write_text("\n\n".join(problems) + "\n", encoding="utf-8")
        print(f"Saved in {log}")
    print("==================================")


# --- Tasks -----------------------------------------------------------------

def task_build(system, compiler):
    configure(system, compiler, CONFIG)
    compile_project(compiler, build_command(compiler, CONFIG))
    if NO_TEST:
        return
    exit_code = run_tests("ctest", "--test-dir", BUILD.as_posix(), "-C", CONFIG, "-T", "test",
        "--output-on-failure", "-VV",
        *(["-j32"] if system == "ubuntu" and compiler != "wasm" else []))
    if exit_code == 0:
        package(compiler)
    print_summary(exit_code)  # Last, so that it ends the output.
    if exit_code != 0:
        sys.exit(exit_code)


def build_test_file(system, compiler):
    """Build the test of one source file and copy it where launch.json expects it."""
    source = Path(TEST_FILE).resolve()
    try:
        relative = source.relative_to(ROOT / "test")
    except ValueError:
        sys.exit(f"error: {source} is not in the test folder")
    if relative.suffix != ".cpp" or relative.name == "main.cpp":
        sys.exit("error: open a test .cpp file first")
    # Same naming rule as test/CMakeLists.txt.
    name = re.sub(r"[^A-Za-z0-9_]", "_", "test_" + relative.with_suffix("").as_posix())

    configure(system, compiler, CONFIG)
    compile_project(compiler, [*build_command(compiler, CONFIG), "--target", name])

    folder = BUILD / "test"
    if compiler in ("msvc", "clangcl"):
        folder = folder / CONFIG
    suffix = ".exe" if system == "windows" else ""
    copy(ROOT / folder / (name + suffix), ROOT / "target" / ("current_test" + suffix))


def task_sanitize(system, compiler):
    configure(system, compiler, "Debug", "-DSANITIZER:BOOL=ON")
    compile_project(compiler, build_command(compiler, "Debug"))
    exit_code = run_tests("ctest", "--test-dir", BUILD.as_posix(), "-j10", "-C", "Debug", "-T", "test",
        "--output-on-failure", "--verbose")
    print_summary(exit_code)
    if exit_code != 0:
        sys.exit(exit_code)


def task_coverage(system, compiler):
    # The build also runs the tests and generates the report.
    configure(system, compiler, "Debug", "-DCOVERAGE:BOOL=ON")
    command = build_command(compiler, "Debug")
    if "--parallel" not in command:  # Coverage was always built in parallel.
        command += ["--parallel", str(os.cpu_count() or 4)]
    compile_project(compiler, command)
    upload_coverage(system, compiler)


def task_codeql(system, compiler):
    configure(system, compiler, "Debug")
    build = build_command(compiler, "Debug")
    # In GitHub Actions, the codeql-action init/analyze steps trace the build.
    if os.environ.get("GITHUB_ACTIONS") == "true":
        run(*build)
        return
    database = (BUILD / "codeql-db").as_posix()
    run("codeql", "database", "create", database, "--language=cpp",
        "--source-root=.", "--overwrite",
        "--command=" + " ".join(build if REBUILD else build + ["--clean-first"]))
    run("codeql", "database", "analyze", database, "codeql/cpp-queries",
        "--download", "--format=sarif-latest", f"--output={(BUILD / 'results.sarif').as_posix()}")


TASKS = {"build": task_build, "sanitize": task_sanitize,
         "coverage": task_coverage, "codeql": task_codeql}


def clear(system, compiler):
    """Delete the build trees and artifacts, all of them or a subset."""
    # Editor helpers at the root of target/: the next build recreates them.
    for name in ("compile_commands.json", "current_test", "current_test.exe"):
        if not DRY_RUN:
            (ROOT / "target" / name).unlink(missing_ok=True)
    pattern = f"{system or '*'}-{compiler or '*'}"
    if system is None:
        paths = [ROOT / "target", ROOT / "release"]
    else:
        paths = [path for folder in ("target", "release")
                 for path in (ROOT / folder).glob(pattern)]
    for path in paths:
        if not path.exists():
            continue
        print(f"> remove {path}")
        if not DRY_RUN:
            remove_tree(path)

    for folder in ("target", "release"):
        prune(ROOT / folder)


def prune(folder, depth=2):
    """Remove folder if it is empty or only holds _deps, children first.

    depth limits the recursion to target/<platform>/<task>.
    """
    if not folder.is_dir():
        return False
    remaining = []
    for child in folder.iterdir():
        # Never look inside _deps: it belongs to the build tree holding it.
        if child.name != "_deps" and depth and child.is_dir() and prune(child, depth - 1):
            continue
        remaining.append(child.name)
    if any(name != "_deps" for name in remaining):
        return False
    print(f"> remove unused {folder}")
    if not DRY_RUN:
        remove_tree(folder)
    return True


DESCRIPTIONS = {
    "build": "Build, tests and artifacts (release or debug)",
    "sanitize": "Debug build and tests with sanitizers",
    "coverage": "Coverage report (and Codecov upload)",
    "codeql": "Static analysis with CodeQL",
}


def show_help():
    """Print the list of commands, in color when the terminal allows it."""
    color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
    if color and WINDOWS:
        os.system("")  # Enables ANSI escape codes in the Windows console.

    def paint(code, text):
        return f"\033[{code}m{text}\033[0m" if color else text

    print(paint("1", "\nkiss") + " - build, test and analyze the project\n")
    print("Usage: python kiss.py <task> <os> <compiler> [options]")

    for task, systems in SUPPORTED.items():
        print(f"\n{paint('1;36', task.upper())}  {DESCRIPTIONS[task]}")
        for system, compilers in systems.items():
            names = "  ".join(paint("32", compiler) for compiler in compilers)
            print(f"  {system:<9}{names}")

    sections = {
        "OTHER COMMANDS": [
            ("clear [<os> [<compiler>]]", "Delete build trees and artifacts"),
            ("help", "Show this help"),
        ],
        "OPTIONS": [
            ("--config debug|release", "Build configuration (default: release)"),
            ("--dry-run", "Print the commands without running them"),
            ("--no-setup", "Do not install tools"),
            ("--no-test", "Build only (build task)"),
            ("--test-file <path>", "Build only the test of this file (build task)"),
            ("--keep-going", "Do not stop the build at the first error"),
            ("--rebuild", "Recompile everything, keep configuration and deps"),
            ("--clean", "Delete the recipe's build tree first"),
        ],
        "EXAMPLES": [
            ("build windows msvc", ""),
            ("build ubuntu gcc12 --config debug", ""),
            ("sanitize ubuntu clang14 --dry-run", ""),
            ("clear windows", ""),
        ],
    }
    for title, rows in sections.items():
        print(f"\n{paint('1;36', title)}")
        for command, description in rows:
            if title == "EXAMPLES":
                command = "python kiss.py " + command
            print(f"  {command:<28}{description}".rstrip())
    print()


def main():
    global DRY_RUN, BUILD, RELEASE, CONFIG, REBUILD, KEEP_GOING, NO_TEST, TEST_FILE
    if sys.argv[1:] in ([], ["help"], ["-h"], ["--help"]):
        show_help()
        return

    parser = argparse.ArgumentParser(description="Run a CI recipe.")
    parser.add_argument("task", choices=[*SUPPORTED, "clear"])
    parser.add_argument("os", nargs="?", choices=["ubuntu", "windows"])
    parser.add_argument("compiler", nargs="?")
    parser.add_argument("--dry-run", action="store_true", help="print commands only")
    parser.add_argument("--no-setup", action="store_true", help="do not install tools")
    parser.add_argument("--clean", action="store_true",
                        help="delete this recipe's build tree first")
    parser.add_argument("--config", choices=["debug", "release"], type=str.lower,
                        help="build configuration (build task only)")
    parser.add_argument("--rebuild", action="store_true",
                        help="recompile everything")
    parser.add_argument("--keep-going", action="store_true",
                        help="do not stop at the first build error")
    parser.add_argument("--no-test", action="store_true", help="build only")
    parser.add_argument("--test-file", help="build only the test of this file")
    args = parser.parse_args()
    if (args.no_test or args.test_file) and args.task != "build":
        parser.error("--no-test and --test-file only apply to the build task")
    if args.config and args.task != "build":
        parser.error("--config only applies to the build task")

    DRY_RUN = args.dry_run
    REBUILD = args.rebuild
    KEEP_GOING = args.keep_going
    NO_TEST = args.no_test
    TEST_FILE = args.test_file
    if args.task == "clear":
        known = {c for systems in SUPPORTED.values()
                 for s, compilers in systems.items()
                 if s == args.os for c in compilers}
        if args.compiler and args.compiler not in known:
            parser.error(f"unknown compiler for {args.os}: {args.compiler}")
        clear(args.os, args.compiler)
        return

    if args.compiler not in SUPPORTED[args.task].get(args.os, []):
        parser.error("unknown recipe, see: python kiss.py help")
    if not DRY_RUN and (args.os == "windows") != WINDOWS:
        parser.error(f"a '{args.os}' recipe cannot run on this system")

    platform = f"{args.os}-{args.compiler}"
    BUILD = Path("target") / platform / args.task
    RELEASE = Path("release") / platform
    if args.task == "build":
        # One tree per configuration, so that switching does not rebuild.
        CONFIG = (args.config or "release").title()
        BUILD = BUILD.with_name(f"build-{CONFIG.lower()}")
        RELEASE = RELEASE / CONFIG.lower()
    if args.clean and not DRY_RUN:
        remove_tree(ROOT / BUILD)

    setup(args.task, args.os, args.compiler, not args.no_setup)
    task = build_test_file if TEST_FILE else TASKS[args.task]
    task(args.os, args.compiler)


if __name__ == "__main__":
    main()
