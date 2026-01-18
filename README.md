# AI AC more like ai anti-aimbot for now, there is a LOT of stuff to change tho for fully usefull ac, but for now its just research.

Lightweight anti-cheat system based on **player behavior analysis** and **machine learning.**, for now our main concern is aimbot.

## What to change for MVP
* First of all cleanup the code cuz there's a lot of stuff left over
* Implement multi-frame capture instead of per frame send
* Differentiate between noclip, aimbot .... other models right now it's in single file
* More features per model
* Use websocket instead of HTTP api or at least secure it more




# Preview
[Preview](https://youtu.be/9QttEK68AVM)

## Features

* Behavioral detection (aim patterns)
* Machine learning–based classification (Random Forest)
* External system (no memory injection)
* Real-time detection via HTTP API
* False-positive reduction using suspicion accumulation
* Dataset collection & retraining workflow
* Modular and extensible architecture

## Architecture Overview

```
[ Game Client (Lua / FiveM) ]
            |
            |  HTTP JSON
            v
[ AntiCheat Server (Python + FastAPI) ]
            |
            |  ML Models (joblib)
            v
[ Cheat Classification + Suspicion System ]
```

## Modes of Operation
The system supports three modes:
### 1. `collect`
Used to gather training data.
* Client sends telemetry + manual labels
* Data is appended to CSV dataset
* Labels:
* `label_noclip`: 0 / 1
* `label_aimbot`: 0 / 1
### 2. `train`
Trains machine learning models from collected data.
* Separate models for:
* noclip detection
* aimbot detection
* Models are saved to disk (`.pkl`)
### 3. `detect`
Runs real-time cheat detection.
* Incoming data is classified by trained models
* Player suspicion score is updated
* Player is flagged only after multiple detections

## Data Collected (Client Side)
Examples of telemetry sent from the client:
* Player position and velocity
* Vertical speed and height above ground
* Camera pitch & heading deltas
* Camera rotation speed
* Aim stability (jitter)
* Time between actions
* Shot angle relative to target
* Shooting and free-aim state

This allows detection based on **behavioral patterns**, not single events.



## Machine Learning

* Algorithm: **Random Forest Classifier**
* Reasoning:
* Handles non-linear data well
* Robust to noise
* Works well with small/medium datasets
* Easy to retrain and tune

### Models

* **Noclip model**
* Movement & physics-based features
* **Aimbot model**
* Aim movement, timing, and stability features
* Trained only on shooting samples

Additional techniques:

* Class balancing
* Cross-validation
* Grid search for hyperparameters
* Threshold analysis for false-positive control



## Suspicion System

To prevent bans from single bad frames:

* Each player has a suspicion counter
* Counter increases on suspicious detections
* Counter decreases during normal behavior
* Player is flagged only after exceeding a threshold

This acts as a temporal filter over ML predictions.



## Running the Server

### Install dependencies

```bash
pip install fastapi uvicorn pandas numpy scikit-learn joblib
```

### Train models

```bash
python anticheat.py --mode train --dataset training_data.csv
```

### Run in collect mode

```bash
python anticheat.py --mode collect
```

### Run in detect mode

```bash
python anticheat.py --mode detect
```


## Client Integration (FiveM)

* Client collects telemetry in a Lua thread
* Data is sent via HTTP to the anti-cheat server
* Labels can be set manually during data collection
* Detection results are returned as:
* `ok`
* `flag`
* `collected`


## Advantages

* No invasive memory scanning
* Cheat detection based on player behavior
* Harder to bypass than signature-based systems
* Game-agnostic core design
* Easy to extend with new cheat detectors
* Actual competition to hard to detect via rule based things such as aimbot

## Limitations

* Requires labeled training data
* Initial heuristics need tuning per game
* ML accuracy depends on data quality
* Prototype-level implementation (research/learning focus)


## Future Improvements

* Additional cheat types (speedhack, triggerbot)
* Dynamic thresholds per server
* Online model retraining
* Admin dashboard with visualizations
* Per-player behavior profiling


## Disclaimer

This project is for **educational and research purposes**.
Not intended for use in commercial anti-cheat systems without further hardening.
