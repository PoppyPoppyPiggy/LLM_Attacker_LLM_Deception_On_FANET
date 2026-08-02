# MAVFTP NAK code 3 (InvalidDataSize) — RESOLVED

Status: **RESOLVED**. Verified live against md3 FC (sysid 3) over `tcp:127.0.0.1:5760`.

## Cause (confirmed by reproduction)
The MAVFTP request rides inside `FILE_TRANSFER_PROTOCOL.payload`, a **fixed 251-byte
array**. The first 12 bytes are the MAVFTP header, packed little-endian as:

```
struct  <H B B B B B B I
        seq  session  opcode  size  req_opcode  burst_complete  pad(=0)  offset
        (2)   (1)      (1)     (1)     (1)          (1)           (1)      (4)      = 12 bytes
```
followed by up to 239 data bytes.

`size` = **the count of VALID data bytes in this request** (for ListDirectory/OpenFileRO
that is the path length; for ReadFile it is the number of bytes to read). NAK3
`InvalidDataSize` is returned when `size` does not match the real data length — the
prior-audit code set `size` to the **padded 251-byte array length** (or to 0), so the FC
rejected it.

## Reproduction (live, md3)
```
ResetSessions                         -> ACK
ListDirectory('/')  size=251 (WRONG)  -> NAK code=3  (InvalidDataSize)   # reproduced
ListDirectory('/')  size=1  (len('/'))-> ACK  data=b'DAntennaTracker..DBlimp..DTools..'
ListDirectory('/logs') size=5         -> ACK  data=b'F00000002.BIN\t1490203..DLASTLOG.TXT'
```

## Fix + full round-trip (live, md3)
```
OpenFileRO('/logs/LASTLOG.TXT') size=17 -> ACK  session=0  file_size=3
ReadFile(session=0, offset=0, size=3)   -> ACK  bytes=3  data=b'4\r\n'   # = LASTLOG content
OpenFileRO('/logs/00000002.BIN') size=18-> ACK  session=0  file_size=1490203  # matches `ls`
TerminateSession
```

## Framing rule (the fix)
- Pack the 12-byte header with `struct.pack("<HBBBBBBI", seq, session, opcode, size,
  req_opcode, burst_complete, 0, offset)`.
- Set `size = len(data)` for List/Open (path bytes), `size = bytes_to_read` for Read.
- Append the data bytes, then **zero-pad the whole payload to exactly 251 bytes** before
  `file_transfer_protocol_send(0, target_system, target_component, payload[:251])`.
- Increment `seq` each request; `session` comes back from the OpenFileRO ACK.

## MAVFTP filesystem root (ArduPilot SITL)
Root `/` maps to the ArduPilot source tree; **`/logs`** holds the dataflash `.BIN` files.
NAK code 10 = FileNotFound (e.g. `/APM`, `@ROMFS` not present in this SITL). NAK code 6 =
EndOfFile (returned if ReadFile `size`=0). pymavlink also ships a full `pymavlink.mavftp`
`MAVFTP` class that packs the header identically (`FTP_OP.pack`).

## Transcription fields (mavftp_read)
`OpenFileRO` -> **session id + file size** (uint32 in ACK data); `ReadFile(session,
offset, size)` -> data chunk with echoed `ofs`. Fields: **session, offset, size**.
