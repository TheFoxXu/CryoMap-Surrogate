"""Repository-relative source and table layout shared with the module exports."""
from pathlib import Path

MODELS = ("RDK-408S", "RDK-400B", "RDE-418D4")

# Lowest complete interior whole-contour RMSE among unweighted degrees 1–5.
PUBLISHED_DEGREES = {
    "RDK-408S": {50: (3, 2), 60: (2, 2)},
    "RDE-418D4": {50: (4, 3), 60: (4, 3)},
}

RDK408S_DATA = Path("cryocoolers/RDK-408S/data")
RDK408S_PDF = RDK408S_DATA / "raw/capacity_map.pdf"
RDK408S_DIGITIZATION_QA = Path("outputs/qa/rdk408s_digitization")

SOURCE_CURVES = Path("interim/source_curves.csv")
FIT_SAMPLES = Path("processed/fit_samples.csv")
INTERSECTIONS = Path("processed/intersections.csv")

CURVE_COLUMNS = ["frequency_Hz", "stage", "contour_id", "vertex", "T1_K", "T2_K",
                 "load_W", "Q_W", "source_page", "source_path", "pdf_x_pt", "pdf_y_pt"]
FIT_COLUMNS = ["frequency_Hz", "stage", "contour_id", "T1_K", "T2_K", "load_W",
               "source_page", "source_path", "sampling_method"]
NODE_COLUMNS = ["frequency_Hz", "T1_K", "T2_K", "Q1_W", "Q2_W", "source_page",
                "intersection_method", "gap_pt", "pdf_x_pt", "pdf_y_pt"]
