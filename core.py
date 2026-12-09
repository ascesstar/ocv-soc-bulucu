"""OCV -> SoC cekirdek mantigi (streamlit/plotly'den bagimsiz, tek basina test edilebilir)."""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.interpolate import PchipInterpolator

DATA_DIR = Path(__file__).parent / "data"
VOLTAGE_COL = "Voltage_V"
SOC_COL = "SoC_Percentage"


def clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """CSV'yi dogrula ve interpolasyona uygun hale getir (voltaja gore sirali, tekrarsiz, monoton)."""
    missing = {VOLTAGE_COL, SOC_COL} - set(df.columns)
    if missing:
        raise ValueError(f"CSV'de su sutunlar eksik: {', '.join(sorted(missing))}")
    df = df[[VOLTAGE_COL, SOC_COL]].apply(pd.to_numeric, errors="coerce").dropna()
    # ayni voltaj birden fazla satirda varsa ortalamasini al
    df = df.groupby(VOLTAGE_COL, as_index=False)[SOC_COL].mean().sort_values(VOLTAGE_COL)
    if len(df) < 4:
        raise ValueError("En az 4 farkli voltaj noktasi gerekli.")
    # SoC voltajla birlikte artmali; kucuk gurultuleri duzelt
    df[SOC_COL] = np.maximum.accumulate(df[SOC_COL].to_numpy())
    df = df.drop_duplicates(subset=SOC_COL, keep="first")
    return df.reset_index(drop=True)


class OCVCurve:
    """Bir kimyanin OCV-SoC egrisi. Monoton PCHIP interpolasyonu kullanir (tasma yapmaz)."""

    def __init__(self, name: str, df: pd.DataFrame):
        self.name = name
        self.df = clean_dataframe(df)
        v = self.df[VOLTAGE_COL].to_numpy(dtype=float)
        s = self.df[SOC_COL].to_numpy(dtype=float)
        self.v_min, self.v_max = float(v[0]), float(v[-1])
        self.soc_min, self.soc_max = float(s[0]), float(s[-1])
        self._soc_of_v = PchipInterpolator(v, s)
        self._v_of_soc = PchipInterpolator(s, v)
        self._dv_dsoc = self._v_of_soc.derivative()

    # --- voltaj -> SoC ---
    def soc_from_voltage(self, v: float):
        """(soc, durum) dondurur. durum: 'ok' | 'below' | 'above'."""
        if v < self.v_min:
            return self.soc_min, "below"
        if v > self.v_max:
            return self.soc_max, "above"
        return float(self._soc_of_v(v)), "ok"

    def soc_band(self, v: float, tol_mv: float):
        """Voltaj olcumu +-tol_mV hatali ise SoC araligi (alt, ust)."""
        dv = tol_mv / 1000.0
        lo, _ = self.soc_from_voltage(v - dv)
        hi, _ = self.soc_from_voltage(v + dv)
        return lo, hi

    # --- SoC -> voltaj ve egim ---
    def voltage_from_soc(self, soc):
        return self._v_of_soc(np.clip(soc, self.soc_min, self.soc_max))

    def slope_mv_per_pct(self, soc):
        """Egim dV/dSoC, mV / %SoC birimiyle."""
        return self._dv_dsoc(np.clip(soc, self.soc_min, self.soc_max)) * 1000.0

    def soc_error_pct(self, soc, tol_mv: float):
        """+-tol_mV voltaj hatasinin SoC'de yarattigi yaklasik hata (+-%), egimden."""
        slope = np.maximum(self.slope_mv_per_pct(soc), 1e-3)
        return np.minimum(tol_mv / slope, 100.0)

    def grid(self, n: int = 401):
        soc = np.linspace(self.soc_min, self.soc_max, n)
        return soc, self.voltage_from_soc(soc)

    def plateau(self, threshold_mv_per_pct: float = 4.0):
        """Egimin esigin altinda kaldigi en uzun SoC araligi (baslangic, bitis) ya da None."""
        soc = np.linspace(self.soc_min, self.soc_max, 1001)
        flat = self.slope_mv_per_pct(soc) < threshold_mv_per_pct
        best, start = None, None
        for i, f in enumerate(flat):
            if f and start is None:
                start = i
            if (not f or i == len(flat) - 1) and start is not None:
                end = i if f else i - 1
                if best is None or end - start > best[1] - best[0]:
                    best = (start, end)
                start = None
        if best is None:
            return None
        return float(soc[best[0]]), float(soc[best[1]])


def load_default_curves() -> dict:
    return {
        "NMC": OCVCurve("NMC", pd.read_csv(DATA_DIR / "nmc.csv")),
        "LFP": OCVCurve("LFP", pd.read_csv(DATA_DIR / "lfp.csv")),
    }
