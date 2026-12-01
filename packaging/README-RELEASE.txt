WormsPy 2 — Windows Standalone Release
=======================================

1. Quick start
--------------
- Double-click wormspy.exe to open the microscope acquisition app.
  If no cameras/config are set up yet, click "Launch in Simulator (--sim)"
  in the startup dialog to try the full interface with a simulated worm.
  The bottom control bar is ordered:
  SESSION | STAGE POSITION | CAMERAS | TRACKING | RECORDING | FOCUS & CALIBRATION.
  Click anywhere in the STAGE POSITION XY grid to move the stage directly
  within its configured safe range (red dot updates at 1 Hz).
- Double-click wormspy-review.exe to browse sessions, inspect recordings,
  view calcium statistics, and queue analysis pipelines.

2. Microscope rig setup (optional — needed only for real hardware)
------------------------------------------------------------------
1. Install Teledyne FLIR Spinnaker SDK 4.x (matching Windows 64-bit).
2. Unpack the Python 3.12 PySpin wheel shipped with Spinnaker SDK:
   drag spinnaker_python-*-cp312-*-win_amd64.whl onto install-pyspin.bat
   (or double-click install-pyspin.bat to search/prompt).
   This populates the pyspin\PySpin\ folder next to wormspy.exe.
3. Copy config\rig.example.toml to config\rig.toml and enter:
   - [cameras.clock] serial and [cameras.follower] serial
   - [stage] xy_port and z_port (plus [stage.safe_range_um] z limits)
   - [paths] data_root (where recordings are saved)
4. Close SpinView and Zaber Launcher before starting wormspy.exe.

3. Default gamepad controls
---------------------------
- Left stick:            Move XY (proportional; overrides tracking)
- Right stick (vert.):   Move Z (focus)
- X:                     Start / stop tracking
- B:                     Start / stop recording
- Y:                     Set focus (remember current Z plane)
- A:                     Return to saved focus plane
