RUNNER V2 tester package

How to run on another PC:

1. Extract the zip to a normal folder, for example Desktop\RUNNER V2.
2. Make sure the game window is open and logged in.
3. Double-click INSTALL_RUNNER_V2_ENV.bat once.
4. Double-click Start_RUNNER_V2.bat.
5. In the app, keep window keyword as M2, then click Scan Window.
6. Click Lock Window, then Start Combat.

How to update:

1. Close RUNNER V2.
2. Double-click update_runner_v2.bat.
3. Start RUNNER V2 again.

Notes:

- Start_RUNNER_V2.bat asks for administrator permission because V2 reads and calls game process memory.
- Each Start Combat click clears logs\runner_v2.log and starts a fresh log.
- If Scan Window finds 0 windows, send logs\runner_v2.log back. It will include a visible-window preview.
- V2 does not need the YOLO model for this memory-only combat test.
- Required Python packages are only pywin32 and psutil.
