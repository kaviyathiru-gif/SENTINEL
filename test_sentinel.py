import numpy as np
import torch

from backend.sentinel_nids import SentinelDetector, SentinelNIDS
from backend.verifiers import scan_url, verify_email


def test_model_forward_shape():
    model = SentinelNIDS(num_features=12, num_classes=5)
    x = torch.randn(4, 12)
    out = model(x)
    assert out.shape == (4, 5)


def test_detector_predict_flow():
    detector = SentinelDetector(num_features=12)
    res = detector.predict_flow(np.zeros(12, dtype=np.float32))
    assert "predicted_class" in res
    assert len(res["probabilities"]) == 5


def test_verify_email():
    ok = verify_email("analyst@example.org")
    assert ok["syntax_valid"] is True
    bad = verify_email("temp@mailinator.com")
    assert bad["is_disposable"] is True


def test_scan_url_owned_and_malicious():
    safe = scan_url("https://myportfolio.dev/about", owned_domains=["myportfolio.dev"])
    assert safe["is_owned_website"] is True
    assert safe["verdict"] == "SAFE"

    mal = scan_url("https://myportfolio.dev/search?q=<script>alert(1)</script>", owned_domains=["myportfolio.dev"])
    assert mal["verdict"] in ("SUSPICIOUS", "MALICIOUS")
