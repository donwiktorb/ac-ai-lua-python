from __future__ import annotations

import argparse
from pathlib import Path
from typing import List, Optional
from collections import defaultdict, deque

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split, GridSearchCV
from sklearn.metrics import accuracy_score
import joblib

from sklearn.model_selection import cross_val_score
from sklearn.metrics import classification_report, confusion_matrix
import uvicorn

class ACData(BaseModel):
    player: int
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float

    pitch_delta: float = Field(alias="pitchDelta")
    heading_delta: float = Field(alias="headingDelta")
    target_dist: float = Field(alias="targetDist")
    is_shooting: bool = Field(alias="isShooting")
    is_noclip_state: bool = Field(alias="isNoClipState")
    isFreeAiming: bool = Field(alias="isFreeAiming")

    label_noclip: Optional[int] = None
    label_aimbot: Optional[int] = None

    shot_angle_to_target: float = Field(0.0, alias="shotAngleToTarget")

    timestamp: Optional[float] = None

    
    def speed(self) -> float:
        return (self.vx ** 2 + self.vy ** 2 + self.vz ** 2) ** 0.5

    def angle_speed(self) -> float:
        return (self.pitch_delta ** 2 + self.heading_delta ** 2) ** 0.5

    def features_for_noclip(self) -> List[float]:
        s = self.speed()
        return [
            self.vx,
            self.vy,
            self.vz,
            s,
            self.z,
            abs(self.vz),
            1.0 if self.is_noclip_state else 0.0,
        ]






class AntiCheatServer:
    def __init__(self, mode: str, dataset_path: Path, model_dir: Path):
        if mode not in {"collect", "detect"}:
            raise ValueError("mode must be either 'collect' or 'detect'")
        self.mode = mode
        self.dataset_path = dataset_path
        self.model_dir = model_dir

        self._noclip_model: Optional[RandomForestClassifier] = None
        self._aimbot_model: Optional[RandomForestClassifier] = None

        
        self._suspicion = defaultdict(int)

        
        self._last_timestamp: dict[int, float] = {}
        self._angle_history: dict[int, deque] = defaultdict(
            lambda: deque(maxlen=5)
        )

        self.app = FastAPI(title="AntiCheatServer")
        self._configure_routes()

    

    def load_models(self) -> None:
        noclip_path = self.model_dir / "noclip_model.pkl"
        aimbot_path = self.model_dir / "aimbot_model.pkl"
        if not noclip_path.exists() or not aimbot_path.exists():
            raise RuntimeError(
                f"Model files not found in {self.model_dir}; run training first"
            )
        self._noclip_model = joblib.load(noclip_path)
        self._aimbot_model = joblib.load(aimbot_path)

    def train_models(self, test_size: float = 0.2, n_estimators: int = 100) -> None:
        if not self.dataset_path.exists():
            raise RuntimeError(f"Dataset {self.dataset_path} does not exist")

        df = pd.read_csv(self.dataset_path)

        
        required_cols = [
            "player",
            "vx", "vy", "vz", "speed", "z", "abs_vz",
            "is_noclip_state",
            "pitch_delta", "heading_delta",
            "is_shooting",
            "label_noclip", "label_aimbot",
            "shot_angle_to_target", "isFreeAiming",
        ]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise RuntimeError(f"Dataset missing columns: {missing}")

        
        if "timestamp" not in df.columns:
            df["timestamp"] = (
                df.groupby("player").cumcount().astype(float) * 100.0
            )

        
        X_nc = df[["vx", "vy", "vz", "speed", "z", "abs_vz", "is_noclip_state"]]
        y_nc = df["label_noclip"].astype(int)

        X_train_nc, X_test_nc, y_train_nc, y_test_nc = train_test_split(
            X_nc, y_nc, test_size=test_size, random_state=42, stratify=y_nc
        )

        nc_model = RandomForestClassifier(
            n_estimators=n_estimators,
            random_state=42,
            class_weight="balanced",
        )
        nc_model.fit(X_train_nc, y_train_nc)
        preds_nc = nc_model.predict(X_test_nc)
        print(f"Noclip model accuracy: {accuracy_score(y_test_nc, preds_nc):.3f}")

        
        df_ab = df[df["is_shooting"] == 1].copy()

        
        df_ab["angle_speed"] = (
            df_ab["pitch_delta"] ** 2 + df_ab["heading_delta"] ** 2
        ) ** 0.5

        
        df_ab["time_diff"] = (
            df_ab.groupby("player")["timestamp"]
            .diff()
            .fillna(999.0) / 1000.0
        )

        
        df_ab["aim_jitter"] = (
            df_ab.groupby("player")["angle_speed"]
            .rolling(5, min_periods=1)
            .std()
            .reset_index(0, drop=True)
            .fillna(0.0)
        )

        X_ab = df_ab[
            [
                "pitch_delta",
                "heading_delta",
                "shot_angle_to_target",
                "isFreeAiming",
                "angle_speed",
                "time_diff",
                "aim_jitter",
            ]
        ]
        y_ab = df_ab["label_aimbot"].astype(int)

        print("Aimbot training label counts (shots only):")
        print(y_ab.value_counts())

        X_train_ab, X_test_ab, y_train_ab, y_test_ab = train_test_split(
            X_ab, y_ab, test_size=test_size, random_state=42, stratify=y_ab
        )

        
        param_grid = {
            "n_estimators": [100, 200, 400],
            "max_depth": [None, 10, 20],
            "min_samples_leaf": [1, 3, 5],
        }
        base_rf = RandomForestClassifier(
            random_state=42, class_weight="balanced"
        )
        grid = GridSearchCV(
            base_rf, param_grid, cv=3, n_jobs=-1, scoring="f1"
        )
        grid.fit(X_train_ab, y_train_ab)
        print("Best params:", grid.best_params_)
        print("Best score:", grid.best_score_)

        ab_model: RandomForestClassifier = grid.best_estimator_
        preds_ab = ab_model.predict(X_test_ab)
        print(f"Aimbot model accuracy: {accuracy_score(y_test_ab, preds_ab):.3f}")

        
        self.model_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump(nc_model, self.model_dir / "noclip_model.pkl")
        joblib.dump(ab_model, self.model_dir / "aimbot_model.pkl")
        print(f"Models saved to {self.model_dir}")

        print("Confusion matrix:")
        print(confusion_matrix(y_test_ab, preds_ab))
        print("\nReport:")
        print(classification_report(y_test_ab, preds_ab, digits=3))
        

        scores = cross_val_score(ab_model, X_ab, y_ab, cv=5, scoring="f1")
        print("CV F1 scores:", scores, "mean:", scores.mean())
        y_proba = ab_model.predict_proba(X_test_ab)[:, 1]  

        
        for thr in [0.3, 0.4, 0.5, 0.6, 0.7]:
            y_pred_thr = (y_proba >= thr).astype(int)
            cm = confusion_matrix(y_test_ab, y_pred_thr)
            tn, fp, fn, tp = cm.ravel()
            print(f"thr={thr:.2f}  fp={fp} fn={fn}  prec={tp/(tp+fp):.3f}  rec={tp/(tp+fn):.3f}")



    

    def _configure_routes(self) -> None:
        @self.app.post("/ac/data")
        async def ac_data(data: ACData):
            if self.mode == "collect":
                
                if data.label_noclip is None or data.label_aimbot is None:
                    raise HTTPException(
                        status_code=400,
                        detail="label_noclip and label_aimbot must be provided in collection mode",
                    )
                self._append_to_dataset(data)
                return "collected"

            
            if self._noclip_model is None or self._aimbot_model is None:
                self.load_models()

            
            nc_feat = data.features_for_noclip()
            nc_df = pd.DataFrame(
                [nc_feat],
                columns=["vx", "vy", "vz", "speed", "z", "abs_vz", "is_noclip_state"],
            )
            noclip_pred = self._noclip_model.predict(nc_df)[0]

            
            angle_speed = data.angle_speed()

            
            ts = data.timestamp
            last_ts = self._last_timestamp.get(data.player)
            if ts is None or last_ts is None:
                time_diff = 999.0
            else:
                dt_ms = ts - last_ts
                if dt_ms <= 0:
                    dt_ms = 1
                time_diff = dt_ms / 1000.0
            if ts is not None:
                self._last_timestamp[data.player] = ts

            
            hist = self._angle_history[data.player]
            hist.append(angle_speed)
            aim_jitter = float(np.std(hist)) if len(hist) > 1 else 0.0

            ab_feat = [
                data.pitch_delta,
                data.heading_delta,
                data.shot_angle_to_target,
                1.0 if data.isFreeAiming else 0.0,
                angle_speed,
                time_diff,
                aim_jitter,
            ]
            ab_df = pd.DataFrame(
                [ab_feat],
                columns=[
                    "pitch_delta",
                    "heading_delta",
                    "shot_angle_to_target",
                    "isFreeAiming",
                    "angle_speed",
                    "time_diff",
                    "aim_jitter",
                ],
            )
            aimbot_pred = self._aimbot_model.predict(ab_df)[0]

            flagged_now = bool(noclip_pred) or bool(aimbot_pred)

            # prevent from being banned cuz of one bad frame/tick for now
            if flagged_now:
                print("CHEATING")
                self._suspicion[data.player] += 1
            else:
                self._suspicion[data.player] = max(0, self._suspicion[data.player] - 1)

            if self._suspicion[data.player] >= 5:
                print(f"[AC] Player {data.player} FLAGGED (suspicion={self._suspicion[data.player]})")
                return "flag"

            return "ok"

    

    def _append_to_dataset(self, data: ACData) -> None:
        row = {
            "player": data.player,
            "x": data.x,
            "y": data.y,
            "z": data.z,
            "vx": data.vx,
            "vy": data.vy,
            "vz": data.vz,
            "speed": data.speed(),
            "abs_vz": abs(data.vz),
            "is_noclip_state": 1.0 if data.is_noclip_state else 0.0,
            "pitch_delta": data.pitch_delta,
            "heading_delta": data.heading_delta,
            "is_shooting": 1.0 if data.is_shooting else 0.0,
            "label_noclip": data.label_noclip,
            "label_aimbot": data.label_aimbot,
            "shot_angle_to_target": data.shot_angle_to_target,
            "isFreeAiming": 1.0 if data.isFreeAiming else 0.0,
            "timestamp": float(data.timestamp) if data.timestamp is not None else 0.0,
        }

        file_exists = self.dataset_path.exists()
        with open(self.dataset_path, "a") as f:
            if not file_exists:
                f.write(",".join(row.keys()) + "\n")
            f.write(",".join(str(row[k]) for k in row.keys()) + "\n")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="run collect or train"
    )
    parser.add_argument(
        "--mode",
        choices=["collect", "detect", "train"],
        required=True,
    )
    parser.add_argument(
        "--dataset",
        default="training_data.csv",
    )
    parser.add_argument(
        "--model-dir", default="models"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--port", type=int, default=5555
    )
    parser.add_argument(
        "--n-estimators",
        type=int,
        default=100
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> None:
    args = parse_args(argv)
    dataset_path = Path(args.dataset)
    model_dir = Path(args.model_dir)

    if args.mode == "train":
        server = AntiCheatServer(
            mode="collect", dataset_path=dataset_path, model_dir=model_dir
        )
        server.train_models(n_estimators=args.n_estimators)
        return

    
    server = AntiCheatServer(
        mode=args.mode, dataset_path=dataset_path, model_dir=model_dir
    )

    uvicorn.run(server.app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
