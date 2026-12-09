"""Li-ion OCV (Acik Devre Voltaji) -> anlik SoC (%) bulucu.

Calistirmak icin:  streamlit run app.py
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import OCVCurve, load_default_curves

st.set_page_config(page_title="Li-ion OCV → SoC Bulucu", page_icon="🔋", layout="wide")

COLORS = {"NMC": "#d95f02", "LFP": "#1b7f79"}
GRAY = "#6b7280"


@st.cache_resource
def default_curves():
    return load_default_curves()


def get_curve(name: str, uploaded, defaults: dict) -> OCVCurve:
    """Kullanici CSV yuklediyse onu, yoksa varsayilan egriyi kullan."""
    if uploaded is None:
        return defaults[name]
    try:
        return OCVCurve(name, pd.read_csv(uploaded))
    except Exception as exc:  # noqa: BLE001 - kullaniciya anlasilir mesaj goster
        st.sidebar.error(f"{name} CSV okunamadi: {exc}. Varsayılan veri kullanılıyor.")
        return defaults[name]


# ----------------------------------------------------------------- kenar cubugu
defaults = default_curves()

st.sidebar.header("Ayarlar")
mode = st.sidebar.radio("Hücre kimyası", ["NMC", "LFP", "Karşılaştır (ikisi)"], index=2)
selected = ["NMC", "LFP"] if mode.startswith("Karşılaştır") else [mode]

voltage = st.sidebar.number_input(
    "Ölçtüğün açık devre voltajı (V)", min_value=2.0, max_value=4.5, value=3.30, step=0.01, format="%.3f"
)
tol_mv = st.sidebar.slider("Voltmetre hata payı (± mV)", 1, 50, 10)

with st.sidebar.expander("Kendi CSV verini yükle (isteğe bağlı)"):
    st.caption("Sütunlar: Voltage_V, SoC_Percentage")
    up_nmc = st.file_uploader("NMC CSV", type="csv", key="up_nmc")
    up_lfp = st.file_uploader("LFP CSV", type="csv", key="up_lfp")

curves = {
    "NMC": get_curve("NMC", up_nmc, defaults),
    "LFP": get_curve("LFP", up_lfp, defaults),
}

# ----------------------------------------------------------------------- baslik
st.title("🔋 Li-ion OCV → SoC Bulucu")
st.caption(
    "Dinlenmiş bir Li-ion hücrenin açık devre voltajından (OCV) anlık şarj durumunu (% SoC) "
    "interpolasyonla hesaplar. NMC ve LFP kimyalarını karşılaştırır."
)

tab_finder, tab_plateau, tab_data = st.tabs(["SoC Bulucu", "NMC vs LFP: Plato Analizi", "Veri ve Notlar"])

# ------------------------------------------------------------- sekme 1: bulucu
with tab_finder:
    cols = st.columns(len(selected))
    results = {}
    for col, name in zip(cols, selected):
        curve = curves[name]
        soc, status = curve.soc_from_voltage(voltage)
        lo, hi = curve.soc_band(voltage, tol_mv)
        results[name] = (soc, status, lo, hi)
        with col:
            st.subheader(name)
            if status == "ok":
                st.metric("Tahmini SoC", f"%{soc:.1f}")
                st.caption(f"±{tol_mv} mV hatayla: %{lo:.1f} – %{hi:.1f}")
                if hi - lo > 15:
                    st.warning(
                        f"Bu voltajda belirsizlik çok geniş (%{hi - lo:.0f} puan). "
                        "Eğri burada düz (plato), voltajdan SoC tahmini güvenilmez."
                    )
            elif status == "below":
                st.metric("Tahmini SoC", "%0")
                st.warning(f"{voltage:.3f} V, {name} tablosunun altında ({curve.v_min:.2f} V): hücre boş kabul edilir.")
            else:
                st.metric("Tahmini SoC", "%100")
                st.warning(f"{voltage:.3f} V, {name} tablosunun üstünde ({curve.v_max:.2f} V): hücre dolu ya da şarjda olabilir.")

    fig = go.Figure()
    for name in selected:
        curve = curves[name]
        soc_grid, v_grid = curve.grid()
        soc, status, lo, hi = results[name]
        color = COLORS[name]
        fig.add_trace(go.Scatter(x=soc_grid, y=v_grid, mode="lines", name=f"{name} OCV eğrisi", line=dict(color=color, width=3)))
        fig.add_trace(
            go.Scatter(
                x=curve.df["SoC_Percentage"], y=curve.df["Voltage_V"], mode="markers",
                name=f"{name} veri noktaları", marker=dict(color=color, size=6, opacity=0.5),
            )
        )
        if status == "ok":
            fig.add_trace(
                go.Scatter(
                    x=[lo, hi], y=[voltage, voltage], mode="lines", name=f"{name} ±{tol_mv} mV belirsizlik",
                    line=dict(color=color, width=12), opacity=0.35,
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=[soc], y=[voltage], mode="markers+text", name=f"{name} tahmin",
                    marker=dict(color=color, size=14, line=dict(color="white", width=2)),
                    text=[f"%{soc:.1f}"], textposition="top center",
                )
            )
    fig.add_hline(y=voltage, line_dash="dash", line_color=GRAY, annotation_text=f"{voltage:.3f} V")
    fig.update_layout(
        title="OCV – SoC eğrisi ve girilen voltaj",
        xaxis_title="Şarj durumu, SoC (%)", yaxis_title="Açık devre voltajı (V)",
        legend=dict(orientation="h", yanchor="bottom", y=-0.35), height=520,
    )
    st.plotly_chart(fig)

    st.info(
        "OCV ölçümü yalnızca **dinlenmiş** hücrede geçerlidir (yük kesildikten sonra voltaj oturana kadar "
        "bekle; LFP'de bu uzun sürebilir ve histerezis de vardır). Yük altında ölçülen voltaj SoC'yi yanlış gösterir."
    )

# ----------------------------------------------------------- sekme 2: plato
with tab_plateau:
    st.markdown(
        "**LFP'de voltajdan SoC bulmak neden zor?** LFP eğrisinin büyük bölümü neredeyse düz (voltaj platosu). "
        "Voltaj çok az değişirken SoC çok değişir; bu yüzden küçük bir ölçüm hatası büyük SoC hatasına yol açar."
    )
    threshold = st.slider("Plato eşiği: eğim bunun altındaysa 'düz' say (mV / %SoC)", 1.0, 10.0, 4.0, 0.5)

    # 1) iki egri ust uste + plato golgesi
    fig_cmp = go.Figure()
    for name in ["NMC", "LFP"]:
        soc_grid, v_grid = curves[name].grid()
        fig_cmp.add_trace(go.Scatter(x=soc_grid, y=v_grid, mode="lines", name=name, line=dict(color=COLORS[name], width=3)))
    lfp_plateau = curves["LFP"].plateau(threshold)
    if lfp_plateau:
        fig_cmp.add_vrect(
            x0=lfp_plateau[0], x1=lfp_plateau[1], fillcolor=COLORS["LFP"], opacity=0.12, line_width=0,
            annotation_text="LFP platosu", annotation_position="top left",
        )
    fig_cmp.update_layout(
        title="NMC ve LFP OCV eğrileri", xaxis_title="SoC (%)", yaxis_title="OCV (V)", height=420,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3),
    )
    st.plotly_chart(fig_cmp)

    # 2) hata grafigi: +-tol mV hatanin SoC hatasi
    fig_err = go.Figure()
    for name in ["NMC", "LFP"]:
        soc_grid = np.linspace(curves[name].soc_min, curves[name].soc_max, 401)
        fig_err.add_trace(
            go.Scatter(
                x=soc_grid, y=curves[name].soc_error_pct(soc_grid, tol_mv), mode="lines",
                name=name, line=dict(color=COLORS[name], width=3),
            )
        )
    fig_err.update_layout(
        title=f"±{tol_mv} mV voltaj hatasının yarattığı yaklaşık SoC hatası",
        xaxis_title="SoC (%)", yaxis_title="SoC hatası (± %)", yaxis_range=[0, 30], height=420,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3),
    )
    st.plotly_chart(fig_err)
    st.caption("Grafik 0–30 arasında kırpıldı; uçlardaki (çok dik) bölgeler zaten güvenilir.")

    # 3) ozet metrikler
    c1, c2, c3 = st.columns(3)
    if lfp_plateau:
        mask = (np.linspace(0, 100, 1001) >= lfp_plateau[0]) & (np.linspace(0, 100, 1001) <= lfp_plateau[1])
        grid = np.linspace(0, 100, 1001)[mask]
        lfp_mean_err = float(np.mean(curves["LFP"].soc_error_pct(grid, tol_mv)))
        nmc_mean_err = float(np.mean(curves["NMC"].soc_error_pct(grid, tol_mv)))
        c1.metric("LFP plato aralığı", f"%{lfp_plateau[0]:.0f} – %{lfp_plateau[1]:.0f}")
        c2.metric(f"LFP ortalama hata (±{tol_mv} mV)", f"±%{lfp_mean_err:.1f}")
        c3.metric("NMC aynı SoC aralığında", f"±%{nmc_mean_err:.1f}")
    else:
        c1.metric("LFP plato aralığı", "bulunamadı")
        st.caption("Eşiği büyütmeyi dene.")

# ------------------------------------------------------------ sekme 3: veri
with tab_data:
    st.subheader("Kullanılan OCV – SoC tabloları")
    d1, d2 = st.columns(2)
    d1.markdown("**NMC**")
    d1.dataframe(curves["NMC"].df, hide_index=True)
    d2.markdown("**LFP**")
    d2.dataframe(curves["LFP"].df, hide_index=True)
    st.markdown(
        """
**Yöntem:** Tablo noktaları arasında monoton kübik interpolasyon (SciPy `PchipInterpolator`) kullanılır.
Düz kübik spline'ın aksine eğriyi taşırıp voltajla ters yönde SoC üretmez.

**Veri hakkında not:** Varsayılan tablolar, literatürde ve Battery University gibi kaynaklarda verilen *tipik* NMC/LFP
OCV–SoC değerlerini temsil eden yaklaşık değerlerdir; belirli bir hücrenin ölçümü değildir. Gerçek bir hücreyle
çalışıyorsan kenar çubuğundan kendi CSV'ni (`Voltage_V, SoC_Percentage`) yükleyebilirsin.

**Sınırlar:** OCV–SoC ilişkisi sıcaklığa, hücre yaşına ve (özellikle LFP'de) histereze bağlıdır; bu araç tek bir
referans eğri kullanır.
"""
    )
