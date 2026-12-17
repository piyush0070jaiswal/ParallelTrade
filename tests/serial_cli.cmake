cmake_minimum_required(VERSION 3.20)
string(RANDOM LENGTH 12 suffix)
set(root "serial-tests-${suffix}")

function(simulate name input status pattern)
    execute_process(COMMAND "${program}" simulate --mode serial --input "${fixtures}/${input}.csv"
        --output "${root}/${name}" ${ARGN}
        RESULT_VARIABLE code OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT "${code}" STREQUAL "${status}" OR NOT "${out}${err}" MATCHES "${pattern}")
        message(FATAL_ERROR "simulate ${name} returned ${code} with ${out}${err}")
    endif()
endfunction()

function(compare_run name expected)
    foreach(file IN ITEMS decisions ledger trades portfolio config)
        execute_process(COMMAND "${CMAKE_COMMAND}" -E compare_files
            "${root}/${name}/${file}.csv" "${fixtures}/expected/${expected}/${file}.csv"
            RESULT_VARIABLE differs)
        if(differs)
            message(FATAL_ERROR "${name}/${file}.csv differs from the serial reference")
        endif()
    endforeach()
endfunction()

simulate(default two_symbols 0 "Final cash: 9999250 paise")
simulate(contention competing_cash 0 "Final cash: 159250 paise" --cash-paise 160000)
simulate(repeat two_symbols 0 "P&L: -750 paise")
simulate(default two_symbols 1 "choose a new output" --cash-paise 0)
simulate(invalid two_symbols 2 "requires a nonnegative" --cash-paise -1)
simulate(empty two_symbols 0 "Final cash: 0 paise" --cash-paise 0)
if(EXISTS "${root}/invalid" OR EXISTS "${root}/default.partial")
    message(FATAL_ERROR "unexpected leftover export")
endif()
compare_run(default default)
compare_run(contention contention)
compare_run(repeat default)
