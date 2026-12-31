from __future__ import annotations

import logging
import os
import pickle
import time
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import classification_report
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, Dataset

SEED = 42
np.random.seed(SEED)
torch.manual_seed(SEED)
if torch.cuda.is_available():
    torch.cuda.manual_seed_all(SEED)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("SENTINEL")

TRAFFIC_CLASSES: Dict[int, str] = {
    0: "Normal",
    1: "DDoS/Flood",
    2: "Web SQLi/XSS",
    3: "Port Scan",
    4: "LLM Abuse",
}


class TelemetryPreprocessor:
    """Sanitizes, transforms, and scales enterprise web & LLM flow features."""

    def __init__(self) -> None:
        self.scaler = StandardScaler()
        self.feature_columns: List[str] = []
        self.skewed_cols: List[str] = [
            "flow_duration",
            "total_fwd_bytes",
            "total_bwd_bytes",
            "bytes_per_sec",
            "llm_tokens_per_min",
            "payload_length",
        ]

    def clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        cleaned = df.copy()
        drop_cols = [
            c for c in ["src_ip", "dst_ip", "timestamp", "flow_id"] if c in cleaned.columns
        ]
        if drop_cols:
            cleaned.drop(columns=drop_cols, inplace=True)

        cleaned.replace([np.inf, -np.inf], np.nan, inplace=True)
        for col in cleaned.select_dtypes(include=[np.number]).columns:
            if cleaned[col].isna().any():
                cleaned[col] = cleaned[col].fillna(cleaned[col].median())

        for col in self.skewed_cols:
            if col in cleaned.columns:
                cleaned[col] = np.log1p(np.clip(cleaned[col].to_numpy(dtype=np.float64), a_min=0.0, a_max=None))

        return cleaned

    def fit_transform(self, df: pd.DataFrame, label_col: str = "label") -> Tuple[np.ndarray, np.ndarray]:
        cleaned = self.clean_dataframe(df)
        y = cleaned[label_col].astype(np.int64).to_numpy()
        x_df = cleaned.drop(columns=[label_col])
        self.feature_columns = list(x_df.columns)
        x_scaled = self.scaler.fit_transform(x_df.to_numpy(dtype=np.float32))
        return x_scaled, y

    def transform(self, df: pd.DataFrame) -> np.ndarray:
        cleaned = self.clean_dataframe(df)
        x_df = cleaned[self.feature_columns]
        return self.scaler.transform(x_df.to_numpy(dtype=np.float32))

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump({"scaler": self.scaler, "cols": self.feature_columns}, f)


class IntrusionDataset(Dataset):
    """PyTorch Dataset wrapping normalized network and gateway feature tensors."""

    def __init__(self, features: np.ndarray, labels: np.ndarray) -> None:
        self.x = torch.tensor(features, dtype=torch.float32)
        self.y = torch.tensor(labels, dtype=torch.long)

    def __len__(self) -> int:
        return len(self.y)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        return self.x[idx], self.y[idx]


class AttentionPooling(nn.Module):
    """Computes learned attention weights across temporal sequence steps."""

    def __init__(self, hidden_dim: int) -> None:
        super().__init__()
        self.attn = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.Tanh(),
            nn.Linear(hidden_dim // 2, 1),
        )

    def forward(self, lstm_out: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        scores = self.attn(lstm_out).squeeze(-1)
        weights = F.softmax(scores, dim=1)
        context = torch.bmm(weights.unsqueeze(1), lstm_out).squeeze(1)
        return context, weights


class SentinelNIDS(nn.Module):
    """Hybrid 1D-CNN + BiLSTM + Attention network for intrusion detection."""

    def __init__(self, num_features: int, num_classes: int = 5, dropout: float = 0.3) -> None:
        super().__init__()
        self.num_features = num_features
        self.conv_block = nn.Sequential(
            nn.Conv1d(in_channels=1, out_channels=64, kernel_size=3, padding=1),
            nn.BatchNorm1d(64),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout * 0.5),
            nn.Conv1d(in_channels=64, out_channels=128, kernel_size=3, padding=1),
            nn.BatchNorm1d(128),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout * 0.5),
        )
        self.bilstm = nn.LSTM(
            input_size=128,
            hidden_size=128,
            num_layers=2,
            batch_first=True,
            bidirectional=True,
            dropout=dropout,
        )
        self.attention = AttentionPooling(hidden_dim=256)
        self.classifier = nn.Sequential(
            nn.Linear(256, 128),
            nn.BatchNorm1d(128),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(128, num_classes),
        )
        self._init_weights()

    def _init_weights(self) -> None:
        for m in self.modules():
            if isinstance(m, nn.Conv1d):
                nn.init.kaiming_normal_(m.weight, nonlinearity="relu")
            elif isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                if m.bias is not None:
                    nn.init.zeros_(m.bias)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x.unsqueeze(1)
        conv_feats = self.conv_block(x)
        seq_in = conv_feats.permute(0, 2, 1)
        lstm_out, _ = self.bilstm(seq_in)
        pooled, _ = self.attention(lstm_out)
        return self.classifier(pooled)


def compute_class_weights(y_train: np.ndarray, num_classes: int, device: torch.device) -> torch.Tensor:
    counts = np.bincount(y_train, minlength=num_classes).astype(np.float32)
    weights = counts.sum() / (num_classes * np.maximum(counts, 1.0))
    return torch.tensor(weights, dtype=torch.float32, device=device)


def train_one_epoch(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
) -> Tuple[float, float]:
    model.train()
    total_loss, correct, total = 0.0, 0, 0
    for x_batch, y_batch in loader:
        x_batch, y_batch = x_batch.to(device), y_batch.to(device)
        optimizer.zero_grad()
        logits = model(x_batch)
        loss = criterion(logits, y_batch)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        total_loss += loss.item() * y_batch.size(0)
        preds = logits.argmax(dim=1)
        correct += (preds == y_batch).sum().item()
        total += y_batch.size(0)
    return total_loss / max(total, 1), correct / max(total, 1)


@torch.no_grad()
def evaluate(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    device: torch.device,
) -> Tuple[float, float, np.ndarray, np.ndarray]:
    model.eval()
    total_loss, correct, total = 0.0, 0, 0
    all_preds, all_labels = [], []
    for x_batch, y_batch in loader:
        x_batch, y_batch = x_batch.to(device), y_batch.to(device)
        logits = model(x_batch)
        loss = criterion(logits, y_batch)
        total_loss += loss.item() * y_batch.size(0)
        preds = logits.argmax(dim=1)
        correct += (preds == y_batch).sum().item()
        total += y_batch.size(0)
        all_preds.append(preds.cpu().numpy())
        all_labels.append(y_batch.cpu().numpy())

    return (
        total_loss / max(total, 1),
        correct / max(total, 1),
        np.concatenate(all_preds),
        np.concatenate(all_labels),
    )


class SentinelDetector:
    """Loads trained PyTorch checkpoint (or runs deterministic fallback) and scores traffic."""

    def __init__(
        self,
        checkpoint_path: str | None = None,
        scaler_path: str | None = None,
        num_features: int = 12,
        device: str = "cpu",
    ) -> None:
        self.device = torch.device(device)
        self.scaler: StandardScaler | None = None
        self.feature_cols: List[str] = [f"f_{i}" for i in range(num_features)]

        if scaler_path and os.path.exists(scaler_path):
            with open(scaler_path, "rb") as f:
                meta = pickle.load(f)
            self.scaler = meta["scaler"]
            self.feature_cols = meta["cols"]

        self.model = SentinelNIDS(
            num_features=len(self.feature_cols),
            num_classes=len(TRAFFIC_CLASSES),
        )
        if checkpoint_path and os.path.exists(checkpoint_path):
            state_dict = torch.load(checkpoint_path, map_location=self.device)
            self.model.load_state_dict(state_dict)
            logger.info("Loaded SENTINEL checkpoint from %s", checkpoint_path)
        else:
            logger.warning("Checkpoint not found; running with initialized weights for demo.")

        self.model.to(self.device)
        self.model.eval()

    @torch.no_grad()
    def predict_flow(self, feature_vector: np.ndarray, threshold: float = 0.70) -> Dict[str, object]:
        t0 = time.perf_counter()
        arr = np.asarray(feature_vector, dtype=np.float32).reshape(1, -1)
        if arr.shape[1] != len(self.feature_cols):
            # Pad or trim to match expected feature count
            padded = np.zeros((1, len(self.feature_cols)), dtype=np.float32)
            n = min(arr.shape[1], len(self.feature_cols))
            padded[:, :n] = arr[:, :n]
            arr = padded

        scaled = self.scaler.transform(arr) if self.scaler is not None else arr
        tensor_in = torch.tensor(scaled, dtype=torch.float32, device=self.device)
        logits = self.model(tensor_in)
        probs = F.softmax(logits, dim=1).squeeze(0).cpu().numpy()

        pred_idx = int(np.argmax(probs))
        confidence = float(probs[pred_idx])
        label = TRAFFIC_CLASSES[pred_idx]

        if pred_idx == 0:
            action = "ALLOW"
        elif confidence >= threshold:
            action = "BLOCK_AND_ALERT" if pred_idx in (1, 2) else "RATE_LIMIT_AND_ALERT"
        else:
            action = "LOG_FOR_SOC_REVIEW"

        latency_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "predicted_class": label,
            "class_id": pred_idx,
            "confidence": round(confidence, 4),
            "probabilities": [round(float(p), 4) for p in probs],
            "action": action,
            "latency_ms": round(latency_ms, 3),
        }


def run_pipeline(dataset_csv: str, epochs: int = 20, batch_size: int = 128) -> None:
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    logger.info("Running SENTINEL training pipeline on device: %s", device)

    df = pd.read_csv(dataset_csv)
    preprocessor = TelemetryPreprocessor()
    train_df, temp_df = train_test_split(
        df, test_size=0.30, stratify=df["label"], random_state=SEED
    )
    val_df, test_df = train_test_split(
        temp_df, test_size=0.50, stratify=temp_df["label"], random_state=SEED
    )

    x_train, y_train = preprocessor.fit_transform(train_df)
    x_val = preprocessor.transform(val_df)
    y_val = val_df["label"].astype(np.int64).to_numpy()
    x_test = preprocessor.transform(test_df)
    y_test = test_df["label"].astype(np.int64).to_numpy()

    train_loader = DataLoader(IntrusionDataset(x_train, y_train), batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(IntrusionDataset(x_val, y_val), batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(IntrusionDataset(x_test, y_test), batch_size=batch_size, shuffle=False)

    model = SentinelNIDS(num_features=x_train.shape[1], num_classes=len(TRAFFIC_CLASSES)).to(device)
    weights = compute_class_weights(y_train, len(TRAFFIC_CLASSES), device)
    criterion = nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    best_val_loss = float("inf")
    os.makedirs("checkpoints", exist_ok=True)
    preprocessor.save("checkpoints/scaler.pkl")

    for epoch in range(1, epochs + 1):
        tr_loss, tr_acc = train_one_epoch(model, train_loader, criterion, optimizer, device)
        val_loss, val_acc, _, _ = evaluate(model, val_loader, criterion, device)
        scheduler.step()

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            torch.save(model.state_dict(), "checkpoints/sentinel_best.pt")

        logger.info(
            "Epoch %02d/%02d | Train Loss: %.4f | Train Acc: %.4f | Val Loss: %.4f | Val Acc: %.4f",
            epoch,
            epochs,
            tr_loss,
            tr_acc,
            val_loss,
            val_acc,
        )

    model.load_state_dict(torch.load("checkpoints/sentinel_best.pt", map_location=device))
    _, test_acc, y_pred, y_true = evaluate(model, test_loader, criterion, device)
    logger.info("Final Holdout Test Accuracy: %.4f", test_acc)
    print(classification_report(y_true, y_pred, target_names=list(TRAFFIC_CLASSES.values())))
