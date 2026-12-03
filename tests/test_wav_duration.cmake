# spin.r is a single BRA.S instruction that branches to itself (0x60fe).
file(COPY "${FIXTURES}/spin.r" DESTINATION "${CMAKE_CURRENT_BINARY_DIR}")
execute_process(
  COMMAND "${RUN68}" --cpu=musashi "--audio=wav:${OUTPUT}"
    --wav-duration=1 --wav-fade=1 spin.r
  RESULT_VARIABLE status
  TIMEOUT 15)
file(REMOVE "${CMAKE_CURRENT_BINARY_DIR}/spin.r")
if(NOT status STREQUAL "0")
  message(FATAL_ERROR "Timed recording did not stop successfully: ${status}")
endif()

file(SIZE "${OUTPUT}" size)
file(READ "${OUTPUT}" header LIMIT 44 HEX)
file(REMOVE "${OUTPUT}")
if(NOT size EQUAL 250044 OR NOT header STREQUAL
    "52494646b4d0030057415645666d7420100000000100020024f4000090d00300040010006461746190d00300")
  # Check the exact 1-second frame count in both the file and its RIFF header.
  message(FATAL_ERROR "Unexpected WAV size or header: ${size}, ${header}")
endif()
