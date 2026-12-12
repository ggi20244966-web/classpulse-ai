# ClassPulse AI: Intelligent Classroom Monitoring System

Detects whether a teacher is in the teaching zone, marks class punctuality and
writes CSV and PDF reports.

## Folder structure

    classpulse/
    ├── main.py                  commands: import-timetable, classes, run, watch
    ├── setup_zone.py            draw the teacher zone with the mouse
    ├── settings.example.json    copy to settings.json to change settings
    ├── preview.py               live camera view with detections
    ├── setup.bat                one-time install (Windows)
    ├── run.bat                  shortcuts: zone, preview, livetest, watch, dashboard
    ├── requirements.txt
    ├── app/
    │   └── dashboard.py         live status, reports, timetable upload
    ├── core/
    │   ├── config.py            settings and validation
    │   ├── detector.py          YOLO person detection
    │   ├── zone.py              is a person inside the teacher zone?
    │   ├── presence.py          Present / Away smoothing
    │   ├── punctuality.py       ON_TIME / LATE / ABSENT / NO_DATA
    │   ├── video.py             video file and live camera input
    │   ├── pipeline.py          processes a recording, saves evidence
    │   ├── monitor.py           live monitoring with resume
    │   ├── database.py          SQLite storage
    │   └── reports.py           CSV and PDF
    ├── tools/
    │   ├── evaluate.py          accuracy on labelled recordings
    │   └── live_test.py         creates a 5-minute test class
    ├── data/
    │   ├── timetable.csv
    │   ├── evaluation.example.csv
    │   └── videos/              your recordings
    ├── reports/
    │   └── evidence/            blurred arrival snapshots
    └── tests/

## Quick start (Windows)

Open the project folder in a terminal, then:

    setup.bat               one time: installs everything and runs self-checks
    run zone                draw the teacher zone (click points, S saves)
    run preview             check the AI detects you (Q closes)
    run livetest            5-minute test class, watched live
    run dashboard           second terminal: password is shown on screen
    run timetable           load the real timetable (data\timetable.csv)
    run watch               real monitoring of today's classes

If PowerShell says the command is not found, type `.\run zone`.
Sitting at a desk? Put `{"anchor": "center"}` in settings.json.
The rest of this file explains the same steps in full.

## Setup (Python 3.10 or newer)

    python -m venv .venv
    .venv\Scripts\activate          (Windows)
    source .venv/bin/activate       (Linux / macOS)
    pip install -r requirements.txt
    python -m unittest              (all tests should pass)

The YOLO model file downloads on first use, so be online that time.

## Use

Run every command from the project folder.

1. Load the timetable. The CSV replaces the current timetable.

       python main.py import-timetable data/timetable.csv
       python main.py classes

2. Draw the teacher zone once per room and camera position.

       python setup_zone.py --room R101 --source 0

   Check what is detected (press Q to close; close it before `watch`):

       python preview.py --room R101

3. Live: watches all of today's classes in the room.

       python main.py watch --room R101

   If it stops or crashes, run the same command again: saved samples are
   reloaded and the lost time is counted as camera lost. A class already
   recorded today is skipped; add `--redo` to record it again.

4. Recorded video (type on one line on Windows):

       python main.py run --class-id 1 --source data/videos/demo.mp4
           --video-start 09:55:00 --date 2026-11-30

5. Dashboard, in a second terminal:

       set CLASSPULSE_PASSWORD=choose-one            (Windows cmd)
       $env:CLASSPULSE_PASSWORD="choose-one"         (PowerShell)
       export CLASSPULSE_PASSWORD=choose-one         (Linux / macOS)
       streamlit run app/dashboard.py --server.address localhost

### Short demo clips

Set `--video-start` to the class start time and add
`--grace 0.5 --absent-after 1.5` (minutes). The video must reach the absent
limit, otherwise a teacher who never appears is reported as NO_DATA.

## How status is decided

| Rule | Default |
| --- | --- |
| Watching starts | 10 minutes before class |
| Present | seen in 7 of the last 10 samples |
| Arrival time | first sighting of that confirmed visit |
| Away | not seen for 60 seconds |
| ON_TIME / LATE / ABSENT | up to 5 min / up to 15 min / after that |
| NO_DATA | over 30 s of lost video could have hidden an earlier arrival |

Present % is measured over the time that had video. Watched % shows how much
of the class that was.

## Measuring accuracy

Record staged sessions, label them by hand, copy
`data/evaluation.example.csv` to `data/evaluation.csv`, then run:

    python -m tools.evaluate data/evaluation.csv --grace 0.5 --absent-after 1.5

The example rows are short staged clips (on time up to 30 s, late up to 90 s).
Each clip must run from `video_start` to at least 90 s after `class_start`.
For full-length recordings, drop the two flags.

Tune settings on one set of recordings and report results on a different set.

## Troubleshooting

| Problem | Try |
| --- | --- |
| Teacher not detected | include the floor in the zone; set anchor to center; lower confidence to 0.3 |
| Students counted as teacher | make the zone smaller |
| Often "camera lost" on a slow PC | lower sample_fps to 0.5 |
| Webcam does not open | try `--source 1`; close other apps using the camera |

## Limits

- Anyone standing in the teacher zone counts as the teacher. In back-to-back
  classes, a previous teacher who stays on counts for the next class.
- A frozen camera picture is not detected as a lost camera.
- `watch` covers one room and the current day. Start it again each day.
- The dashboard password is basic protection for a local demo.
- Get permission before recording people, and delete raw recordings when done.

## Licence

Ultralytics YOLO is offered under AGPL-3.0 or a paid Enterprise licence.
Check this with the organisers before submitting.
