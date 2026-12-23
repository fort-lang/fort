cmake_minimum_required(VERSION 3.25)
# An address-sanitized build on darwin uses Apple clang: the AddressSanitizer
# runtime of Homebrew clang 19 hangs at exit on darwin 25 (a five-line C program
# did not return in 20 s, 2026-09-25). The asan presets name `clang` on both
# hosts; this is the one place the choice differs. It must precede project().
if(CMAKE_HOST_APPLE AND FORT_SANITIZER STREQUAL "address")
    set(CMAKE_C_COMPILER /usr/bin/clang CACHE FILEPATH "The C compiler" FORCE)
endif()
project(fort LANGUAGES C)

# The gcc preset asks for GCC. On darwin `gcc` is Apple clang under another name,
# so the preset would build with clang and say it built with GCC: stop instead.
if(CMAKE_C_COMPILER MATCHES "(^|/)gcc(-[0-9]+)?$" AND NOT CMAKE_C_COMPILER_ID STREQUAL "GNU")
    message(FATAL_ERROR
        "CMAKE_C_COMPILER=${CMAKE_C_COMPILER} is ${CMAKE_C_COMPILER_ID}, not GCC; "
        "the gcc preset needs GCC, which this host does not provide")
endif()

# ---- toolchain --------------------------------------------------------------
# Use C11 without extensions. Make POSIX.1-2008 visible.
set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

find_program(FORT_CCACHE ccache)
if(FORT_CCACHE)
    set(CMAKE_C_COMPILER_LAUNCHER "${FORT_CCACHE}")
endif()

# The warnings every host C compilation gets.
set(FORT_C_WARNINGS
    -Wall
    -Wextra
    -Wpedantic
    -Werror
    -Wshadow
    -Wvla
    -Wstrict-prototypes
    -Wmissing-prototypes
    -Wundef
)

add_compile_definitions(_POSIX_C_SOURCE=200809L)
add_compile_options(${FORT_C_WARNINGS})

# FORT_SANITIZER instruments each host C target: the compiler and the unit
# tests. The programs the compiler builds are cross-compiled and are never
# instrumented.
include(cmake/sanitizers.cmake)

enable_testing()

find_program(FORT_PYTHON3 NAMES python3 REQUIRED)

set(FORT_TEST_DIR "${CMAKE_SOURCE_DIR}/test")
set(FORT_STD_SRC_DIR "${CMAKE_SOURCE_DIR}/std")
set(FORT_EDITORS_DIR "${CMAKE_SOURCE_DIR}/editors")
set(FORT_STD_DIR "${CMAKE_BINARY_DIR}/std")
set(FORT_FORT_SRC_DIR "${CMAKE_SOURCE_DIR}/src/fort")
# The search root of the compiler's modules. The file src/fort/a/b.ft is the module fort.a.b
# in a whole-program build through this root and in the library fort (D9.11).
set(FORT_SOURCE_ROOT "${CMAKE_SOURCE_DIR}/src")
option(FORT_ENABLE_BOOTSTRAP0 "Build fort through the C-started source chain" ON)
set(FORT_STAGE1_COMPILER "" CACHE FILEPATH
    "External fort compiler that builds working-tree HEAD")

if(FORT_ENABLE_BOOTSTRAP0 AND FORT_STAGE1_COMPILER)
    message(FATAL_ERROR
        "FORT_ENABLE_BOOTSTRAP0=ON does not accept FORT_STAGE1_COMPILER")
elseif(NOT FORT_ENABLE_BOOTSTRAP0 AND NOT FORT_STAGE1_COMPILER)
    message(FATAL_ERROR
        "FORT_ENABLE_BOOTSTRAP0=OFF requires FORT_STAGE1_COMPILER")
endif()

if(FORT_ENABLE_BOOTSTRAP0)
    set(FORT_BOOTSTRAP_DIR "${CMAKE_BINARY_DIR}/bootstrap")
    set(FORT_BOOTSTRAP_REF "${CMAKE_SOURCE_DIR}/tools/bootstrap.ref" CACHE FILEPATH
        "Ordered source revisions for the C-started bootstrap")
else()
    get_filename_component(FORT_STAGE1_COMPILER
        "${FORT_STAGE1_COMPILER}" ABSOLUTE BASE_DIR "${CMAKE_SOURCE_DIR}")
    if(NOT EXISTS "${FORT_STAGE1_COMPILER}")
        message(FATAL_ERROR
            "FORT_STAGE1_COMPILER does not exist: ${FORT_STAGE1_COMPILER}")
    endif()
endif()

if(CMAKE_CROSSCOMPILING)
    message(FATAL_ERROR "fort bootstrap requires a native build")
endif()
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    set(FORT_TARGET "linux")
    set(FORT_TARGET_TRIPLE "x86_64-linux-gnu")
    set(FORT_DEFAULT_TARGET_CC "clang")
    set(FORT_DEFAULT_OPT "opt-18")
    # The predecessor uses dlsym to find the current environment.
    foreach(FORT_DL_LIBRARY IN LISTS CMAKE_DL_LIBS)
        list(APPEND FORT_HEAD_LINK_ARGS "-l${FORT_DL_LIBRARY}")
    endforeach()
elseif(CMAKE_SYSTEM_NAME STREQUAL "Darwin")
    set(FORT_TARGET "darwin")
    # The deployment target is the first macOS for Apple Silicon. std/darwin/os.ft
    # names the same triple.
    set(FORT_TARGET_TRIPLE "arm64-apple-macosx11.0.0")
    set(FORT_DEFAULT_TARGET_CC "clang")
    set(FORT_DEFAULT_OPT "/opt/homebrew/bin/opt")
else()
    message(FATAL_ERROR
        "fort bootstrap supports only native Linux and Darwin hosts")
endif()

# Host tools use the target that CMake selected. This file is build data, not
# an input to the chain.
set(FORT_TARGET_FILE "${CMAKE_BINARY_DIR}/bootstrap/target")
file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/bootstrap")
file(GENERATE OUTPUT "${FORT_TARGET_FILE}"
    CONTENT "${FORT_TARGET_TRIPLE}\n")

if(CMAKE_BUILD_TYPE STREQUAL "Debug")
    set(FORT_STAGE_MODE_ARGS "")
elseif(CMAKE_BUILD_TYPE MATCHES "^(Release|RelWithDebInfo|MinSizeRel)$")
    set(FORT_STAGE_MODE_ARGS --release)
else()
    message(FATAL_ERROR
        "CMAKE_BUILD_TYPE must be Debug, Release, RelWithDebInfo, or MinSizeRel")
endif()

set(FORT_TARGET_CC "${FORT_DEFAULT_TARGET_CC}" CACHE STRING
    "clang that compiles and links the selected target")
set(FORT_OPT "${FORT_DEFAULT_OPT}" CACHE FILEPATH
    "LLVM opt that verifies the selected target")
find_program(FORT_TARGET_CC_PATH NAMES "${FORT_TARGET_CC}" NO_CACHE REQUIRED)
find_program(FORT_OPT_PATH NAMES "${FORT_OPT}" NO_CACHE)
if(NOT FORT_OPT_PATH)
    message(FATAL_ERROR "FORT_OPT: verifier not found: ${FORT_OPT}")
endif()

# ---- the bootstrap compiler ---------------------------------------------------
# bootstrap0/ builds the C compiler fort_bootstrap0 and its tests. Its binary
# directory is FORT_BOOTSTRAP_DIR, so the compiler is bootstrap/fort.
include(cmake/dev_targets.cmake)
if(FORT_ENABLE_BOOTSTRAP0)
    add_subdirectory(bootstrap0 "${FORT_BOOTSTRAP_DIR}")
endif()

# ---- the standard library ------------------------------------------------------
# The target root holds the modules of std/ and those of std/<target>/, each at its path
# below that directory: std/digest/sha256.ft and std/<target>/libc.ft give digest/sha256.ft
# and libc.ft. The directory of another target of FORT_STD_TARGETS gives nothing.
set(FORT_STD_TARGETS linux darwin)
file(GLOB_RECURSE FORT_STD_SOURCES CONFIGURE_DEPENDS RELATIVE "${FORT_STD_SRC_DIR}"
    "${FORT_STD_SRC_DIR}/*.ft")
set(FORT_STD_OUTPUTS "")
foreach(std_relative IN LISTS FORT_STD_SOURCES)
    set(std_name "${std_relative}")
    string(REGEX MATCH "^([^/]+)/(.+)$" std_nested "${std_relative}")
    if(std_nested AND CMAKE_MATCH_1 IN_LIST FORT_STD_TARGETS)
        if(NOT CMAKE_MATCH_1 STREQUAL FORT_TARGET)
            continue()
        endif()
        set(std_name "${CMAKE_MATCH_2}")
    endif()
    set(std_source "${FORT_STD_SRC_DIR}/${std_relative}")
    set(std_output "${FORT_STD_DIR}/${std_name}")
    add_custom_command(
        OUTPUT "${std_output}"
        COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${std_source}" "${std_output}"
        DEPENDS "${std_source}"
        COMMENT "Copying std/${std_relative}"
        VERBATIM
    )
    list(APPEND FORT_STD_OUTPUTS "${std_output}")
endforeach()

add_custom_target(fort_std ALL DEPENDS ${FORT_STD_OUTPUTS})

# ---- the chain of source compilers ---------------------------------------------
# CMake reads, validates, and orders this list. A shell script does not select
# a predecessor. An external stage1 skips the complete list.
if(FORT_ENABLE_BOOTSTRAP0)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${FORT_BOOTSTRAP_REF}")
    set(FORT_PIN_NUMBERS "")
    set(FORT_PIN_SHAS "")
    if(NOT EXISTS "${FORT_BOOTSTRAP_REF}")
        message(FATAL_ERROR "bootstrap reference is missing: ${FORT_BOOTSTRAP_REF}")
    endif()
    file(STRINGS "${FORT_BOOTSTRAP_REF}" FORT_REF_LINES)
    set(FORT_EXPECTED_PIN 1)
    set(FORT_PREVIOUS_PIN "")
    foreach(ref_line IN LISTS FORT_REF_LINES)
        string(STRIP "${ref_line}" ref_line)
        if(ref_line STREQUAL "" OR ref_line MATCHES "^#")
            continue()
        endif()
        if(NOT ref_line MATCHES "^bootstrap-([0-9]+)[ \t]+([^ \t]+)$")
            message(FATAL_ERROR
                "${FORT_BOOTSTRAP_REF}: malformed line: ${ref_line}")
        endif()
        set(pin_number "${CMAKE_MATCH_1}")
        set(pin_sha "${CMAKE_MATCH_2}")
        if(NOT pin_number STREQUAL "${FORT_EXPECTED_PIN}")
            message(FATAL_ERROR
                "${FORT_BOOTSTRAP_REF}: bootstrap-${FORT_EXPECTED_PIN} is expected")
        endif()
        string(LENGTH "${pin_sha}" pin_sha_length)
        if(NOT pin_sha_length EQUAL 40 OR NOT pin_sha MATCHES "^[0-9a-f]+$")
            message(FATAL_ERROR
                "${FORT_BOOTSTRAP_REF}: bootstrap-${pin_number} needs one lowercase full SHA")
        endif()
        execute_process(
            COMMAND git cat-file -t "${pin_sha}"
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            RESULT_VARIABLE pin_commit_status
            OUTPUT_VARIABLE pin_object_type
            OUTPUT_STRIP_TRAILING_WHITESPACE
            ERROR_QUIET
        )
        if(NOT pin_commit_status EQUAL 0 OR NOT pin_object_type STREQUAL "commit")
            message(FATAL_ERROR
                "bootstrap-${pin_number}: ${pin_sha} is no commit object")
        endif()
        execute_process(
            COMMAND git merge-base --is-ancestor "${pin_sha}" HEAD
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            RESULT_VARIABLE pin_ancestor_status
        )
        if(NOT pin_ancestor_status EQUAL 0)
            message(FATAL_ERROR
                "bootstrap-${pin_number}: ${pin_sha} is not an ancestor of HEAD")
        endif()
        if(FORT_PREVIOUS_PIN)
            execute_process(
                COMMAND git merge-base --is-ancestor "${FORT_PREVIOUS_PIN}" "${pin_sha}"
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
                RESULT_VARIABLE pin_order_status
            )
            if(NOT pin_order_status EQUAL 0)
                message(FATAL_ERROR
                    "bootstrap-${pin_number}: ${pin_sha} does not follow its predecessor")
            endif()
        endif()
        execute_process(
            COMMAND git ls-tree -r --name-only "${pin_sha}" -- src/fort std tools/assemble_std.sh
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            RESULT_VARIABLE pin_tree_status
            OUTPUT_VARIABLE pin_tree
            OUTPUT_STRIP_TRAILING_WHITESPACE
        )
        if(NOT pin_tree_status EQUAL 0 OR
           NOT "\n${pin_tree}\n" MATCHES "\nsrc/fort/main\\.ft\n" OR
           NOT "\n${pin_tree}\n" MATCHES "\nstd/rt\\.ft\n")
            message(FATAL_ERROR
                "bootstrap-${pin_number}: revision lacks required src/fort or std sources")
        endif()
        set(pin_has_darwin_pair FALSE)
        if("\n${pin_tree}\n" MATCHES "\nstd/darwin/libc\\.ft\n" AND
           "\n${pin_tree}\n" MATCHES "\nstd/darwin/net\\.ft\n")
            set(pin_has_darwin_pair TRUE)
        endif()
        if(NOT pin_has_darwin_pair)
            message(FATAL_ERROR
                "bootstrap-${pin_number}: revision cannot assemble Darwin sources")
        endif()
        if(NOT "\n${pin_tree}\n" MATCHES "\nstd/linux/libc\\.ft\n" OR
           NOT "\n${pin_tree}\n" MATCHES "\nstd/linux/net\\.ft\n" OR
           NOT "\n${pin_tree}\n" MATCHES "\ntools/assemble_std\\.sh\n")
            message(FATAL_ERROR
                "bootstrap-${pin_number}: revision cannot assemble Linux sources")
        endif()
        list(APPEND FORT_PIN_NUMBERS "${pin_number}")
        list(APPEND FORT_PIN_SHAS "${pin_sha}")
        set(FORT_LAST_PIN_NUMBER "${pin_number}")
        set(FORT_PREVIOUS_PIN "${pin_sha}")
        math(EXPR FORT_EXPECTED_PIN "${FORT_EXPECTED_PIN} + 1")
    endforeach()
    if(NOT FORT_PIN_SHAS)
        message(FATAL_ERROR "${FORT_BOOTSTRAP_REF}: bootstrap-1 is missing")
    endif()
endif()

# ---- the self-hosted compiler --------------------------------------------------
# A nested module, src/fort/fir/flow.ft, is a source of the compiler as src/fort/ast.ft is.
file(GLOB_RECURSE FORT_FORT_SOURCES CONFIGURE_DEPENDS "${FORT_FORT_SRC_DIR}/*.ft")
set(FORT_TREE_SCRIPT "${CMAKE_SOURCE_DIR}/bootstrap0/extract_pin.sh")

if(NOT FORT_ENABLE_BOOTSTRAP0)
    set(FORT_PREVIOUS_COMPILER "${FORT_STAGE1_COMPILER}")
    set(FORT_PREVIOUS_DEPENDENCY "${FORT_STAGE1_COMPILER}")
else()
    set(FORT_PREVIOUS_COMPILER "$<TARGET_FILE:fort_bootstrap0>")
    set(FORT_PREVIOUS_DEPENDENCY fort_bootstrap0)
    list(LENGTH FORT_PIN_SHAS FORT_PIN_COUNT)
    math(EXPR FORT_LAST_PIN_INDEX "${FORT_PIN_COUNT} - 1")
    foreach(pin_index RANGE 0 ${FORT_LAST_PIN_INDEX})
        list(GET FORT_PIN_NUMBERS ${pin_index} pin_number)
        list(GET FORT_PIN_SHAS ${pin_index} pin_sha)
        set(pin_dir "${FORT_BOOTSTRAP_DIR}/bootstrap-${pin_number}")
        set(pin_stamp "${pin_dir}/.assembled-${pin_sha}-${FORT_TARGET}")
        set(pin_binary "${pin_dir}/fort")
        # Some predecessors load rt_float.ft for every closure that holds a float, and a pin after
        # the fold has none, so the predecessor builds the pin with its root plus an empty one, as
        # the last pin builds HEAD below. `touch` keeps a file that the pin holds.
        add_custom_command(
            OUTPUT "${pin_stamp}"
            COMMAND bash "${FORT_TREE_SCRIPT}" "${pin_sha}" "${pin_dir}" "${FORT_TARGET}"
            COMMAND "${CMAKE_COMMAND}" -E touch "${pin_dir}/std/rt_float.ft"
            DEPENDS "${FORT_BOOTSTRAP_REF}" "${FORT_TREE_SCRIPT}"
            COMMENT "Extracting and assembling bootstrap-${pin_number}"
            VERBATIM
        )
        # A pin whose compiler imports fort.<path> finds its modules through the root src.
        # A pin before the long spelling (D9.11) finds them beside its entry file.
        add_custom_command(
            OUTPUT "${pin_binary}"
            COMMAND "${FORT_PREVIOUS_COMPILER}" ${FORT_STAGE_MODE_ARGS}
                --std-dir "${pin_dir}/std"
                -I "${pin_dir}/src"
                --cc "${FORT_TARGET_CC_PATH}"
                -o "${pin_binary}" "${pin_dir}/src/fort/main.ft"
            DEPENDS "${pin_stamp}" ${FORT_PREVIOUS_DEPENDENCY}
            COMMENT "Building bootstrap-${pin_number} with its predecessor"
            VERBATIM
        )
        add_custom_target(fort_bootstrap_${pin_number} DEPENDS "${pin_binary}")
        # bootstrap0/'s contract suites read the tree of the first pin.
        add_custom_target(fort_bootstrap_${pin_number}_source DEPENDS "${pin_stamp}")
        set(FORT_PREVIOUS_COMPILER "${pin_binary}")
        set(FORT_PREVIOUS_DEPENDENCY "${pin_binary}")
    endforeach()
endif()

set(FORT_HEAD_ENTRY "${FORT_FORT_SRC_DIR}/main.ft")
if(FORT_ENABLE_BOOTSTRAP0)
    set(FORT_HEAD_DIR "${FORT_BOOTSTRAP_DIR}/head")
else()
    set(FORT_HEAD_DIR "${CMAKE_BINARY_DIR}/head")
endif()
if(FORT_ENABLE_BOOTSTRAP0 OR FORT_TARGET STREQUAL "linux")
    set(FORT_HEAD_STD "${FORT_HEAD_DIR}/std")
    set(FORT_HEAD_STD_STAMP "${FORT_HEAD_STD}/.assembled")
    if(FORT_ENABLE_BOOTSTRAP0)
        # The last pin expects rt_float. HEAD holds its functions in std.rt.
        list(APPEND FORT_HEAD_STD_COMMANDS
            COMMAND "${CMAKE_COMMAND}" -E touch "${FORT_HEAD_STD}/rt_float.ft")
    endif()
    if(FORT_TARGET STREQUAL "linux")
        set(FORT_BOOTSTRAP_ENVIRONMENT "${CMAKE_SOURCE_DIR}/tools/bootstrap_environment.ft.in")
        list(APPEND FORT_HEAD_STD_COMMANDS COMMAND "${CMAKE_COMMAND}" -E copy_if_different
            "${FORT_BOOTSTRAP_ENVIRONMENT}" "${FORT_HEAD_STD}/environment.ft")
    endif()
    add_custom_command(
        OUTPUT "${FORT_HEAD_STD_STAMP}"
        COMMAND "${CMAKE_COMMAND}" -E rm -rf "${FORT_HEAD_STD}"
        COMMAND "${CMAKE_COMMAND}" -E copy_directory "${FORT_STD_DIR}" "${FORT_HEAD_STD}"
        ${FORT_HEAD_STD_COMMANDS}
        COMMAND "${CMAKE_COMMAND}" -E touch "${FORT_HEAD_STD_STAMP}"
        DEPENDS fort_std ${FORT_STD_OUTPUTS} ${FORT_BOOTSTRAP_ENVIRONMENT}
        COMMENT "Assembling the predecessor's standard root"
        VERBATIM
    )
    set(FORT_HEAD_STD_DEPENDENCY "${FORT_HEAD_STD_STAMP}")
else()
    set(FORT_HEAD_STD "${FORT_STD_DIR}")
    set(FORT_HEAD_STD_DEPENDENCY fort_std)
endif()
set(FORT_HEAD_BINARY "${FORT_HEAD_DIR}/fort")
add_custom_command(
    OUTPUT "${FORT_HEAD_BINARY}"
    COMMAND "${CMAKE_COMMAND}" -E make_directory "${FORT_HEAD_DIR}"
    COMMAND "${FORT_PREVIOUS_COMPILER}" ${FORT_STAGE_MODE_ARGS}
        --std-dir "${FORT_HEAD_STD}"
        -I "${FORT_SOURCE_ROOT}"
        --cc "${FORT_TARGET_CC_PATH}"
        ${FORT_HEAD_LINK_ARGS}
        -o "${FORT_HEAD_BINARY}" "${FORT_HEAD_ENTRY}"
    DEPENDS ${FORT_HEAD_STD_DEPENDENCY} ${FORT_FORT_SOURCES}
            ${FORT_PREVIOUS_DEPENDENCY}
    COMMENT "Building working-tree HEAD with its predecessor compiler"
    VERBATIM
)

# Keep the target name and output path distinct inside Ninja. The target copies
# the graph output to the public build/fort path.
add_custom_target(fort ALL
    COMMAND "${CMAKE_COMMAND}" -E copy_if_different
            "${FORT_HEAD_BINARY}" "${CMAKE_BINARY_DIR}/fort"
    DEPENDS "${FORT_HEAD_BINARY}"
    COMMENT "Publishing build/fort"
    VERBATIM
)

set(FORT_COMPILER_BINARY "${CMAKE_BINARY_DIR}/fort")

set(FORT_GRAPH_FIXPOINT_COMMAND
    bash "${CMAKE_SOURCE_DIR}/tools/fixpoint.sh" "${CMAKE_BINARY_DIR}/cmake-fixpoint"
    --compiler "${FORT_COMPILER_BINARY}"
    --cc "${FORT_TARGET_CC_PATH}"
    --entry "${FORT_HEAD_ENTRY}"
    --std "${FORT_STD_DIR}"
    --source-root "${FORT_SOURCE_ROOT}"
    --opt "${FORT_OPT_PATH}")
add_test(NAME fixpoint
    COMMAND ${FORT_GRAPH_FIXPOINT_COMMAND}
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(fixpoint PROPERTIES LABELS "fort;integration")

# No function of src/fort, src/lsp, std, test/fort, test/lsp or test/library dels the storage below
# a field or an element of a span whose type has a value drop: such a field ends through the drop of
# its type, so each release stands once. A text scan with a control tree; it needs no compiler.
add_test(NAME drop-fields
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/drop_fields_test.py" --root "${CMAKE_SOURCE_DIR}")
set_tests_properties(drop-fields PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Each runtime entry that src/fort/fir_llvm.ft and src/fort/gen.ft call has the signature of its
# definition in std/rt.ft: the name, each parameter type, the result type and the noreturn state
# (census row E48 of notes/compiler.md 9). A text scan with a control tree; it needs no compiler.
add_test(NAME runtime-table
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/runtime_table_test.py" --root "${CMAKE_SOURCE_DIR}")
set_tests_properties(runtime-table PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# ---- the language server -------------------------------------------------------
# fort_lsp is src/lsp compiled by the production compiler. It stands at the
# build root. The C-started source chain builds that compiler for the native
# target. The linux binary is x86-64 ELF. The darwin binary is arm64 Mach-O.
#
# The search root is src, so that a server module is `lsp.<name>` and never
# `<name>`, and a compiler module is `fort.<name>`, as `fort.flt`.
# The entry file's directory is the first root. No import names a module there.
set(FORT_LSP_SRC_DIR "${CMAKE_SOURCE_DIR}/src/lsp")
file(GLOB_RECURSE FORT_LSP_SOURCES CONFIGURE_DEPENDS "${FORT_LSP_SRC_DIR}/*.ft")
# The binary is `fort-lsp` and the target is `fort_lsp`. Ninja refuses a target
# whose name is also the path of an output in the same directory. And the
# hyphen is the name a language server carries in every other toolchain.
set(FORT_LSP_BINARY "${CMAKE_BINARY_DIR}/fort-lsp")
add_custom_command(
    OUTPUT "${FORT_LSP_BINARY}"
    # The compiler builds for its own target, so no --target is passed (D14.1).
    COMMAND "${FORT_COMPILER_BINARY}" --std-dir "${FORT_STD_DIR}" --cc "${FORT_TARGET_CC_PATH}"
            -I "${FORT_SOURCE_ROOT}"
            -o "${FORT_LSP_BINARY}" "${FORT_LSP_SRC_DIR}/main.ft"
    # Depend on the input files and the target. A custom target creates only an
    # order edge. Without the file inputs, a module edit would not rebuild this binary.
    DEPENDS fort "${FORT_COMPILER_BINARY}" ${FORT_LSP_SOURCES} ${FORT_STD_OUTPUTS}
    COMMENT "Compiling src/lsp with the product compiler into fort-lsp"
    VERBATIM
)
add_custom_target(fort_lsp ALL DEPENDS "${FORT_LSP_BINARY}")

# The binary itself uses one recorded script on stdin. Other tests drive the
# server modules inside one program. This test also checks the entry file and
# its standard input and output wiring.
add_test(NAME lsp-binary
    COMMAND bash "${FORT_TEST_DIR}/lsp_binary_test.sh" "${FORT_LSP_BINARY}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(lsp-binary PROPERTIES LABELS "lsp;integration")

# The C helpers of the language tests are compiled for the target by the
# harness; they also build on the host so that -Werror covers them. They are FFI entry points
# declared by the tests, hence no prototypes.
file(GLOB FORT_LANG_FFI_SOURCES CONFIGURE_DEPENDS "${FORT_TEST_DIR}/lang/ffi/*.c")
add_library(lang_ffi_helpers OBJECT ${FORT_LANG_FFI_SOURCES})
target_compile_options(lang_ffi_helpers PRIVATE -Wno-missing-prototypes)

# The language test harness drives the compiler over test/lang.
# The ctests `lang` and `lang-json` use the product compiler. The harness
# validates the directives of the corpus before every run.
set(FORT_LANG_DIR "${FORT_TEST_DIR}/lang")
set(FORT_LANG_HARNESS "${FORT_LANG_DIR}/run_tests.py")
include(ProcessorCount)
ProcessorCount(FORT_LANG_JOBS)
if(FORT_LANG_JOBS EQUAL 0)
    set(FORT_LANG_JOBS 1)
endif()
# --verify-ir runs opt -passes=verify over the `-S` output of every test that
# compiles. Thus, it verifies each module that the emitter writes. It also fails
# a module that calls or declares llvm.memcpy: each copy is llvm.memmove (D19.3).
#
# The compiler's own modules: each test/fort/**/<x>_test.ft outside support/ is a
# run test in the directive format. Each test imports a src/fort module with `-I` and asserts
# what its comments promise. The harness takes the corpus root, so the same
# run_tests.py judges both.
#
# The product compiler compiles these modules. They import the current source
# and use the current standard library.
set(FORT_MODULE_TEST_DIR "${FORT_TEST_DIR}/fort")
set(FORT_MODULE_TEST_COMMAND
    "${FORT_PYTHON3}" "${FORT_LANG_HARNESS}"
    --root "${FORT_MODULE_TEST_DIR}"
    --fort "${FORT_COMPILER_BINARY}"
    --std-dir "${FORT_STD_DIR}"
    --cc "${FORT_TARGET_CC_PATH}"
    --target "${FORT_TARGET_TRIPLE}"
    --opt "${FORT_OPT_PATH}"
    --verify-ir
    -j "${FORT_LANG_JOBS}"
)
# The fort CI job checks the analysis entry even when the module shards run separately.
add_test(NAME fir-analysis COMMAND ${FORT_MODULE_TEST_COMMAND} fir_analysis_test.ft)
set_tests_properties(fir-analysis PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV}")
# The corpus runs as FORT_MODULE_SHARDS tests, fort-modules-<k>-of-<n>. Each one
# passes `--shard k/n`, and the parts are disjoint and hold each test once. The
# label `modules` lets the CI job `modules` run one part on a runner of its own.
# The name holds n, so a CI job that asks for a part of another count finds no
# test and fails. The ctest `fort-modules-shards` holds the parts against the
# whole list, and the matrix of the CI job `modules` against 1..n.
set(FORT_MODULE_SHARDS 2)
set(FORT_MODULE_TESTS "")
foreach(part RANGE 1 ${FORT_MODULE_SHARDS})
    set(name "fort-modules-${part}-of-${FORT_MODULE_SHARDS}")
    add_test(NAME "${name}"
        COMMAND ${FORT_MODULE_TEST_COMMAND} --shard "${part}/${FORT_MODULE_SHARDS}")
    set_tests_properties("${name}" PROPERTIES
        LABELS "fort;unit;modules"
        ENVIRONMENT "${FORT_SANITIZER_TEST_ENV}")
    list(APPEND FORT_MODULE_TESTS "${name}")
endforeach()
# Each import of a compiler module names `fort.<path>` (D9.11): long-imports fails when
# tools/long_imports.py would rewrite a file, and it names the file.
add_test(NAME long-imports
    COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/long_imports.py" --check
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(long-imports PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
add_test(NAME fort-modules-shards
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/module_shards_test.py"
            --harness "${FORT_LANG_HARNESS}"
            --root "${FORT_MODULE_TEST_DIR}"
            --parts ${FORT_MODULE_SHARDS}
            --workflow "${CMAKE_SOURCE_DIR}/.github/workflows/fort.yml")
set_tests_properties(fort-modules-shards PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# The language server's modules: test/lsp/<x>_test.ft, in the format of
# test/fort. A corpus of its own, so the label `lsp` selects the server tests
# apart from the compiler tests.
set(FORT_LSP_MODULE_TEST_COMMAND
    "${FORT_PYTHON3}" "${FORT_LANG_HARNESS}"
    --root "${FORT_TEST_DIR}/lsp"
    --fort "${FORT_COMPILER_BINARY}"
    --std-dir "${FORT_STD_DIR}"
    --cc "${FORT_TARGET_CC_PATH}"
    --target "${FORT_TARGET_TRIPLE}"
    --opt "${FORT_OPT_PATH}"
    --verify-ir
    -j "${FORT_LANG_JOBS}"
)
add_test(NAME lsp-modules COMMAND ${FORT_LSP_MODULE_TEST_COMMAND})
set_tests_properties(lsp-modules PROPERTIES
    LABELS "lsp;unit"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV}")

# The FIR tests: test/fir/<pass>/<x>.fir holds a function in the textual form of
# spec/fir.md 13, the pass to run and the expected text. `fort --fir-test` parses
# the file, runs the pass and writes the module; test/fir/run_tests.py compares it.
# The compiler runs natively, so the sanitizer presets instrument it.
add_test(NAME fir
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/fir/run_tests.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}")
set_tests_properties(fir PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# The FIR tests under the pass `run` of fir.interpreter: each function of each test runs with 0
# for each integer parameter and `false` for each `bool`, and the harness counts the ends. A
# function whose parameters take no such value, and a test whose text a pass refuses, cannot
# run, and the harness counts each of them with its reason.
add_test(NAME fir-run-tests
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/fir/run_tests.py" --run
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}")
set_tests_properties(fir-run-tests PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# The run corpus under fir.interpreter (spec/ownership-design.md 3.5): each program of
# test/lang/run and test/lang/programs runs under `fort --fir-run --fir-events`, and each one whose
# externs the interpreter runs gives the stdout, the stderr and the status of its native checked
# build. Only the programs of EXPECTED_EVENTS in the script make an ownership event.
add_test(NAME fir-run
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/fir_run_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}"
            --target "${FORT_TARGET_TRIPLE}"
            -j "${FORT_LANG_JOBS}"
            --events
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(fir-run PROPERTIES
    LABELS "fort;integration"
    PROCESSORS ${FORT_LANG_JOBS}
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Hold the two rules of test/fir_run_test.py that accept a difference between the two runs: the
# memory fault at dead storage (D10.9 rule 2) and a pinned difference. The test builds no program.
add_test(NAME fir_run_rules_selftest
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/fir_run_rules_test.py"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(fir_run_rules_selftest PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# The product language test uses the current compiler and standard library.
# It verifies each module that the compiler emits.
set(FORT_LANG_COMMAND
    "${FORT_PYTHON3}" "${FORT_LANG_HARNESS}"
    --fort "${FORT_COMPILER_BINARY}"
    --std-dir "${FORT_STD_DIR}"
    --cc "${FORT_TARGET_CC_PATH}"
    --target "${FORT_TARGET_TRIPLE}"
    --opt "${FORT_OPT_PATH}"
    --xfail "${FORT_LANG_DIR}/xfail.txt"
    --verify-ir
    -j "${FORT_LANG_JOBS}"
)
add_test(NAME lang COMMAND ${FORT_LANG_COMMAND})
set_tests_properties(lang PROPERTIES LABELS "fort;integration")

# Product check mode runs over the same corpus. It compares JSON and text diagnostics.
# It runs `--index` on each test with a golden index.json file.
# The harness compares the index byte for byte and reports the measured count.
add_test(NAME lang-json COMMAND ${FORT_LANG_COMMAND} --check-json)
set_tests_properties(lang-json PROPERTIES LABELS "fort;integration")
# Each harness run takes FORT_LANG_JOBS processors. Told so, `ctest -j` runs
# nothing beside it; untold, it ran seven tests beside a full-load harness on
# the darwin host and `lang_selftest` reported its 5 s fake compiler as timed
# out (2026-09-25, three presets).
set_tests_properties(${FORT_MODULE_TESTS} lsp-modules lang lang-json
    PROPERTIES PROCESSORS ${FORT_LANG_JOBS})

# The interface file of std against its sources (D9.11): two runs and a moved copy of the root
# write the same bytes, every section checks, and each program of test/lang checks to the same
# error lines against the interface as against the sources. test/library/checker.ft checks a
# program against the interface that `--emit-interface` writes, with no artifact, and it writes
# each section that the check read again as the same text.
add_test(NAME library-interface
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/library/interface_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}"
            -j "${FORT_LANG_JOBS}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(library-interface PROPERTIES
    LABELS "fort;integration"
    PROCESSORS ${FORT_LANG_JOBS}
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# The artifact of `--lib std` (D9.11): two builds write the same bytes, the manifest holds the
# hashes that Python's hashlib gives, the IR module of each target verifies, and each program of
# test/library/programs gives the same output built with `--use std=<artifact>` as built as a
# whole program.
add_test(NAME library-artifact
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/library/artifact_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}"
            --target "${FORT_TARGET_TRIPLE}"
            --opt "${FORT_OPT_PATH}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(library-artifact PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# The run corpus of test/lang built against std.flib (D9.11): each program built with
# `--use std=<artifact>` gives the stdout, stderr and status of its whole-program build, and the
# IR module of each entry unit verifies. One artifact is built for each set of the build mode,
# the bounds mode and the configuration that the programs give.
add_test(NAME library-use
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/library/use_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}"
            --target "${FORT_TARGET_TRIPLE}"
            --opt "${FORT_OPT_PATH}"
            -j "${FORT_LANG_JOBS}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(library-use PROPERTIES
    LABELS "fort;integration"
    PROCESSORS ${FORT_LANG_JOBS}
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# The compiler from libraries (D9.11): library-compiler builds std.flib, then fort.flib from
# src/fort, then the compiler from the two, and holds the IR module that this compiler writes for
# src/fort/main.ft against the one of the product compiler. fort-modules-libraries runs the module
# corpus against the two artifacts, so each test compiles its entry unit alone. The artifacts
# and the cache stay in FORT_LIBRARY_WORK, so a second run is a warm build. The label
# `libraries` holds the two tests, and the CI job `libraries` runs them apart from the
# whole-program jobs. They carry no step label, so `unit` and `integration` leave them out.
set(FORT_LIBRARY_WORK "${CMAKE_BINARY_DIR}/libraries")
add_test(NAME library-compiler
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/library/compiler_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --source-root "${FORT_SOURCE_ROOT}"
            --cc "${FORT_TARGET_CC_PATH}"
            --work "${FORT_LIBRARY_WORK}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(library-compiler PROPERTIES
    LABELS "fort;libraries"
    FIXTURES_SETUP fort_libraries
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
# heap_layout_test.ft links the C file test/lang/ffi/heap_calls.c, which stands in for mmap. A
# test with a `link:` file builds its entry with `-c` and links the object with the C file. With
# `--use` that object holds the entry unit alone, and the link of the C file finds no code of the
# libraries, so this run leaves the test out. The shards of fort-modules run it.
# The release C-string suite uses source builds. These archives use debug mode.
add_test(NAME fort-modules-libraries
    COMMAND ${FORT_MODULE_TEST_COMMAND}
            --use "std=${FORT_LIBRARY_WORK}/std.flib"
            --use "fort=${FORT_LIBRARY_WORK}/fort.flib"
            --cache-dir "${FORT_LIBRARY_WORK}/cache"
            --exclude-exact heap_layout_test.ft)
set_tests_properties(fort-modules-libraries PROPERTIES
    LABELS "fort;libraries"
    FIXTURES_REQUIRED fort_libraries
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV}")

# The cache of the library builds with the real tools (D9.11, toolchain.md 2.3): cold, fill and
# warm builds of test/library/chain give the same program and the same diagnostics, the warm
# build hits each unit, an edit of a body rebuilds one library and no dependent, an edit of a
# declaration rebuilds each dependent, and a corrupt entry is a miss.
add_test(NAME library-cache
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/library/cache_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}"
            --target "${FORT_TARGET_TRIPLE}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(library-cache PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# The interactive test checks line flushing when stdout is a terminal.
# Language tests capture stdout through a pipe and take the non-interactive path.
# test/tty_test.py drives one program through a real pty and a pipe.
# It needs the compiler and the standard root from this build.
add_test(NAME tty
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/tty_test.py"
            --fort "${FORT_COMPILER_BINARY}"
            --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(tty PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# The unit tests of the TextMate grammar in editors/vscode (label unit): they
# compare its keyword and operator lists with the language lists. They also assert the
# scopes it gives the fixtures in test/highlight.
add_test(NAME highlight_selftest
    COMMAND "${FORT_PYTHON3}" -m unittest highlight_test
    WORKING_DIRECTORY "${FORT_TEST_DIR}")
set_tests_properties(highlight_selftest PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold each panic site of src/fort, src/lsp and std against its panic tests (D11.4).
# A site with no test needs a declaration or a line in test/panic_gaps.txt.
add_test(NAME panic_coverage
    COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/panic_coverage.py"
            --root "${CMAKE_SOURCE_DIR}")
set_tests_properties(panic_coverage PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Seed each class of problem of tools/panic_coverage.py in a small tree.
add_test(NAME panic_coverage_selftest
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/panic_coverage_test.py"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(panic_coverage_selftest PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold tools/long_imports.py to small trees: a short import, a local module, the flags, the
# import selectors of grammar.md 2 and a module named `fort`.
add_test(NAME long_imports_selftest
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/long_imports_test.py"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(long_imports_selftest PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold tools/typed_pins.py to a small corpus: the lines it replaces, the files it writes, --check,
# and a compile or a run that does not exit 0.
add_test(NAME typed_pins_selftest
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/typed_pins_test.py"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(typed_pins_selftest PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold the text that std/linux/os.ft and std/darwin/os.ft share after their marker line equal.
add_test(NAME std_os_shared
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/std_os_shared_test.py"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(std_os_shared PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold the runs of tools/fort_lint.py over a list of files of `std/`: one module alone, a module
# of a target directory alone, and the modules of both targets in one run (notes/style.md 3).
add_test(NAME fort_lint_std
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/fort_lint_std_test.py"
            --fort "${FORT_COMPILER_BINARY}" --root "${CMAKE_SOURCE_DIR}")
set_tests_properties(fort_lint_std PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold the rules of tools/fort_lint.py on the audit rows of D9.8, and its boundary functions against
# the ones that the compiler refuses.
add_test(NAME fort_lint_rows
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/fort_lint_rows_test.py"
            --fort "${FORT_COMPILER_BINARY}" --root "${CMAKE_SOURCE_DIR}")
set_tests_properties(fort_lint_rows PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold the library options `--use` and `--cache-dir` of test/lang/run_tests.py (D9.11), and the
# count of llvm.memcpy that `--verify-ir` makes (D19.3).
add_test(NAME lang_harness_selftest
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/lang_harness_test.py"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(lang_harness_selftest PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Hold each anchor of each table in tools/mutations to its source file. One test for each
# table runs `tools/mutate.py --check --strict`, which builds nothing. It fails when an anchor
# does not match its file once, or when the table has no comment. With --strict, a row whose
# replacement text is in the file is stale too, so a mutation round fails this test. A stage
# of a table must not run it: the stage of emitter_bootstrap.json that runs `ctest -L unit`
# excludes it.
file(GLOB FORT_MUTATION_TABLES CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/tools/mutations/*.json")
if(NOT FORT_MUTATION_TABLES)
    message(FATAL_ERROR "fort: tools/mutations holds no mutation table")
endif()
foreach(table IN LISTS FORT_MUTATION_TABLES)
    get_filename_component(table_name "${table}" NAME_WE)
    add_test(NAME mutation_anchors_${table_name}
        COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/mutate.py" "${table}" --check
                --strict --root "${CMAKE_SOURCE_DIR}")
    set_tests_properties(mutation_anchors_${table_name} PROPERTIES
        LABELS "fort;unit"
        ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
endforeach()

# Hold both readings of a row whose anchor is gone and whose replacement is in the file.
# The fixture in test/mutate is not in tools/mutations, so the loop above skips it. Plain
# --check reads the row as applied and exits 0; --check --strict reads it as stale and exits 1.
# A missing fixture makes both exit 1, so the pair holds only when the row reads as applied.
set(FORT_MUTATE_FIXTURE_DIR "${FORT_TEST_DIR}/mutate")
add_test(NAME mutate_check_applied
    COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/mutate.py" strict_table.json --check
            --root "${FORT_MUTATE_FIXTURE_DIR}")
add_test(NAME mutate_check_strict_stale
    COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/mutate.py" strict_table.json --check
            --strict --root "${FORT_MUTATE_FIXTURE_DIR}")
add_test(NAME mutate_strict_needs_check
    COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/mutate.py" strict_table.json --strict
            --root "${FORT_MUTATE_FIXTURE_DIR}")
set_tests_properties(mutate_check_applied mutate_check_strict_stale mutate_strict_needs_check
    PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
set_tests_properties(mutate_check_strict_stale PROPERTIES WILL_FAIL TRUE)
set_tests_properties(mutate_strict_needs_check PROPERTIES
    PASS_REGULAR_EXPRESSION "error: --strict needs --check")

# Check the deepest nesting of D2.11 under a 1 MB stack. The test gives each
# compiler of the build the same type of 254 nested groups.
set(FORT_STACK_DEPTH_COMPILERS --fort "${FORT_COMPILER_BINARY}")
if(TARGET fort_bootstrap0)
    list(APPEND FORT_STACK_DEPTH_COMPILERS --fort "$<TARGET_FILE:fort_bootstrap0>")
endif()
add_test(NAME stack_depth
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/stack_depth_test.py"
            ${FORT_STACK_DEPTH_COMPILERS}
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(stack_depth PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Check the selection rules even after an inventory update.
add_test(NAME ownership-inventory-probes
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/ownership_inventory_probes.py")
set_tests_properties(ownership-inventory-probes PROPERTIES
    LABELS "fort;unit"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Compare the ownership tests and mutation keys with the recorded inventory.
add_test(NAME ownership-inventory
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/ownership_inventory_test.py")
set_tests_properties(ownership-inventory PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")

# Compare the static verdict and the interpreter events for each generated program.
add_test(NAME ownership-comparison
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/ownership_comparison_test.py"
            --fort "${FORT_COMPILER_BINARY}" --std-dir "${FORT_STD_DIR}")
set_tests_properties(ownership-comparison PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Hold the static overwrite rule against the programs that trapped at run time before it: each
# one fails to compile at its old site, with the same diagnostics in every build mode.
add_test(NAME overwrite_oracle
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/overwrite_oracle_test.py"
            --fort "${FORT_COMPILER_BINARY}" --std-dir "${FORT_STD_DIR}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(overwrite_oracle PROPERTIES
    LABELS "fort;integration"
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Hold the split of the null check repair (spec/fir.md 9.4): each sequence of 1 to 4 operands of 5
# forms, as the arguments of a call and as the members of a literal, in 3 build modes and under
# `--fir-run`, with a valid pointer and with a null one.
add_test(NAME null-split
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/null_split_test.py"
            --fort "${FORT_COMPILER_BINARY}" --std-dir "${FORT_STD_DIR}"
            --cc "${FORT_TARGET_CC_PATH}" --target "${FORT_TARGET_TRIPLE}" -j "${FORT_LANG_JOBS}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
set_tests_properties(null-split PROPERTIES
    LABELS "fort;integration"
    PROCESSORS ${FORT_LANG_JOBS}
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Hold the sites of --leak-report, part 2 of the leak rule, in the test trees (test/fort with its
# support modules, test/lsp, test/library and test/lang) for the Linux and the Darwin target, and
# each run of the report at no error, with a control program at one site. Part 1 is a compile
# error, which the build of each test holds.
add_test(NAME leak-sites
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/leak_sites_test.py"
            --fort "${FORT_COMPILER_BINARY}" --root "${CMAKE_SOURCE_DIR}" -j "${FORT_LANG_JOBS}")
set_tests_properties(leak-sites PROPERTIES
    LABELS "fort;integration"
    PROCESSORS ${FORT_LANG_JOBS}
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Hold the emitted IR free of each flag and attribute that adds an undefined state (`nsw`,
# `noundef`, `undef`, a plain `fptosi`), and each `inbounds` and each `unreachable` at a known
# form, in the module of each run entry of test/lang, of the compiler and of the language server,
# for the Linux and the Darwin target, in the checked and in the release mode. The census of
# notes/compiler.md 9 gives each form a row.
add_test(NAME ir-flags
    COMMAND "${FORT_PYTHON3}" "${FORT_TEST_DIR}/ir_flags_test.py"
            --fort "${FORT_COMPILER_BINARY}" --root "${CMAKE_SOURCE_DIR}" -j "${FORT_LANG_JOBS}")
set_tests_properties(ir-flags PROPERTIES
    LABELS "fort;integration"
    PROCESSORS ${FORT_LANG_JOBS}
    ENVIRONMENT "${FORT_SANITIZER_TEST_ENV};PYTHONDONTWRITEBYTECODE=1")

# Node's built-in runner tests the VS Code extension in editors/vscode.
# It converts diagnostic documents into editor shapes.
# It also converts 1-based byte columns to character offsets.
# A fake editor drives activation. The manual smoke test covers real editor behavior.
# Node is optional: this test is its only user, and a build without node
# registers no extension_selftest.
find_program(FORT_NODE NAMES node nodejs)
if(FORT_NODE)
    add_test(NAME extension_selftest
        COMMAND "${FORT_NODE}" --test
        WORKING_DIRECTORY "${FORT_EDITORS_DIR}/vscode")
    set_tests_properties(extension_selftest PROPERTIES LABELS "fort;unit")
else()
    message(STATUS "node not found: extension_selftest is not registered")
endif()

# ---- the gate --------------------------------------------------------------------
# `gate` is the merge gate of the selected target, run from this build directory:
# `check-all`, then the workflow (configure, build, test) of each sanitizer preset of
# the target: asan-debug and ubsan-debug, which both hosts provide. `tools/vm gate` runs it
# under the debug preset in the VM.
set(FORT_GATE_PRESETS asan-debug ubsan-debug)
set(FORT_GATE_COMMANDS "")
foreach(gate_preset IN LISTS FORT_GATE_PRESETS)
    list(APPEND FORT_GATE_COMMANDS
        COMMAND "${CMAKE_COMMAND}" -E echo "gate: workflow ${gate_preset}"
        COMMAND "${CMAKE_COMMAND}" --workflow --preset "${gate_preset}")
endforeach()
add_custom_target(gate
    COMMAND "${CMAKE_COMMAND}" -E echo "gate: check-all"
    COMMAND "${CMAKE_COMMAND}" --build "${CMAKE_BINARY_DIR}" --target check-all
    ${FORT_GATE_COMMANDS}
    COMMAND "${CMAKE_COMMAND}" -E echo "gate: green"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    COMMENT "Running the merge gate of the ${FORT_TARGET} target"
    USES_TERMINAL
    VERBATIM
)


# ---- the development targets -------------------------------------------------------
# cmake/dev_targets.cmake names the steps and the helper functions. These are the
# targets of the fort component and the `-all` targets of both components;
# bootstrap0/CMakeLists.txt defines the `bootstrap0-` targets.
file(GLOB_RECURSE FORT_FORT_C_SOURCES CONFIGURE_DEPENDS
    "${FORT_TEST_DIR}/*.c" "${FORT_TEST_DIR}/*.h")
fort_format_targets("" ${FORT_FORT_C_SOURCES})

# lint: the D1.4 names, the line width and the D9.8 rows of every fort source. fort_lint.py
# reads `fort --index`, so it needs the compiler, and it names --std-dir because
# the library does not stand beside that binary. The C helpers of the corpus build
# with -Werror (lang_ffi_helpers) and have no lint of their own; the harness lints
# the directives of the corpus before every run.
add_custom_target(lint
    COMMAND "${FORT_PYTHON3}" "${CMAKE_SOURCE_DIR}/tools/fort_lint.py"
            --fort "${FORT_COMPILER_BINARY}" --std-dir "${FORT_STD_DIR}" --target "${FORT_TARGET}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    COMMENT "Linting the fort sources"
    VERBATIM)
add_dependencies(lint fort fort_std)

# unit and integration: each test carries one component label, `fort`, `lsp`
# or `bootstrap0`. The top-level ctest also sees the tests of bootstrap0/, so
# these targets select the labels `fort` and `lsp`. Two -L options select the
# tests that match both.
fort_ctest_target(unit "${CMAKE_BINARY_DIR}" -L "^(fort|lsp)$" -L "^unit$")
fort_ctest_target(integration "${CMAKE_BINARY_DIR}" -L "^(fort|lsp)$" -L "^integration$")
add_dependencies(unit fort fort_std fort_lsp)
add_dependencies(integration fort fort_std fort_lsp)
fort_sequence_target(check format-check lint unit integration)

# <step>-all: the step of bootstrap0, when it is part of the build, then of fort.
foreach(step format format-check lint unit integration check)
    if(TARGET bootstrap0-${step})
        fort_sequence_target(${step}-all bootstrap0-${step} ${step})
    else()
        fort_sequence_target(${step}-all ${step})
    endif()
endforeach()
