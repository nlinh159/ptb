from pathlib import Path

import folium
import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from streamlit_folium import st_folium
from streamlit_searchbox import st_searchbox

from distance import driving_matrix, geocode, haversine

# ======================
# CONFIG
# ======================
st.set_page_config(
    page_title="Photobooth Finder HN",
    page_icon="📸",
    layout="centered"
)

BASE_DIR = Path(__file__).parent
DEFAULT_LAT, DEFAULT_LON = 21.0334778, 105.7707209

geolocate = components.declare_component("geolocate", path=str(BASE_DIR / "geolocate"))


# ======================
# DATA + API (có cache)
# ======================
@st.cache_data
def load_data():
    df = pd.read_csv(BASE_DIR / "photobooth_hn.csv")
    # Link Google Maps có !3d<lat>!4d<lon> là toạ độ chính xác của quán. Vài dòng
    # trong CSV lại lưu toạ độ sau dấu @ (tâm khung nhìn), có khi lệch hàng chục km.
    pin = df["Địa chỉ"].str.extract(r"!3d(-?[\d.]+)!4d(-?[\d.]+)").astype(float)
    df["lat"] = pin[0].fillna(df["lat"])
    df["lon"] = pin[1].fillna(df["lon"])
    return df


@st.cache_data(ttl="1d", max_entries=500, show_spinner="Đang tính đường đi...")
def road_distances(lat, lon, destinations):
    return driving_matrix(lat, lon, destinations)


@st.cache_data(ttl="1d", max_entries=500, show_spinner=False)
def search_address(query):
    return geocode(query)


# ======================
# CHỌN VỊ TRÍ
# ======================
# st.session_state.lat / lon là nguồn duy nhất cho vị trí; GPS, tìm địa chỉ và
# bấm bản đồ đều ghi vào đây.
# Phải gán lại mỗi lần chạy: ô tìm địa chỉ gọi st.rerun() trước khi các ô bên dưới
# được vẽ, nếu không Streamlit sẽ xoá giá trị và chúng nhảy về mặc định.
ROAD, AIR = "Đường đi thực tế", "Chim bay (không tốn API)"
DEFAULTS = {"lat": DEFAULT_LAT, "lon": DEFAULT_LON, "mode": ROAD, "max_km": 5}
for state_key, default in DEFAULTS.items():
    st.session_state[state_key] = st.session_state.get(state_key, default)


def set_location(lat, lon):
    st.session_state.lat = min(max(lat, -90.0), 90.0)
    st.session_state.lon = min(max(lon, -180.0), 180.0)


def clear_search():
    """Xoá ô tìm địa chỉ khi vị trí được đổi bằng cách khác."""
    st.session_state.pop("search", None)
    st.session_state.pop("search_msg", None)


def on_gps():
    pos = st.session_state.gps
    if not pos:
        return
    if "error" in pos:
        st.session_state.gps_error = (
            "Bạn chưa cho phép trình duyệt truy cập vị trí."
            if pos["error"] == 1
            else "Không lấy được vị trí."
        ) + " Hãy tìm địa chỉ hoặc bấm vào bản đồ."
    else:
        set_location(pos["lat"], pos["lon"])
        clear_search()


def on_map_click():
    click = (st.session_state.map or {}).get("last_clicked")
    if click:
        set_location(click["lat"], click["lng"])
        clear_search()


def on_search():
    st.session_state.searched = (st.session_state.lat, st.session_state.lon)


def suggest_places(query):
    """Gợi ý cho dropdown: [(nhãn, (lat, lon))]."""
    st.session_state.search_msg = None
    query = query.strip()
    if len(query) < 3:
        return []
    try:
        places = search_address(query)
    except (requests.RequestException, ValueError, KeyError):
        st.session_state.search_msg = (
            "Dịch vụ tìm địa chỉ đang lỗi. Hãy bấm vào bản đồ để chọn vị trí."
        )
        return []
    if not places:
        st.session_state.search_msg = (
            "Không tìm thấy địa chỉ. Thử tên đường hoặc địa danh gần đó."
        )
    return [(label, (lat, lon)) for label, lat, lon in places]


st.title("📸 Photobooth Finder – Hà Nội")
st.subheader("📍 Vị trí của bạn")

geolocate(key="gps", on_change=on_gps)
# st.empty() giữ chỗ cố định, để thông báo hiện/ẩn không làm đóng mục bên dưới.
gps_slot = st.empty()
if gps_error := st.session_state.pop("gps_error", None):
    gps_slot.warning(gps_error)

st_searchbox(
    suggest_places,
    label="Tìm địa chỉ",
    placeholder="VD: Hồ Hoàn Kiếm, ngõ 165 Cầu Giấy...",
    key="search",
    debounce=400,
    submit_function=lambda place: set_location(*place),
    reset_function=clear_search,
    style_overrides={"searchbox": {"optionEmpty": "hidden"}},
)
search_slot = st.empty()
if search_msg := st.session_state.get("search_msg"):
    search_slot.info(search_msg)

with st.expander("Nhập toạ độ thủ công"):
    col_lat, col_lon = st.columns(2)
    col_lat.number_input(
        "Latitude", min_value=-90.0, max_value=90.0, format="%.7f", key="lat",
        on_change=clear_search,
    )
    col_lon.number_input(
        "Longitude", min_value=-180.0, max_value=180.0, format="%.7f", key="lon",
        on_change=clear_search,
    )

user_lat, user_lon = st.session_state.lat, st.session_state.lon

# ======================
# BỘ LỌC
# ======================
use_road = st.radio(
    "Cách tính khoảng cách",
    [ROAD, AIR],
    horizontal=True,
    key="mode",
) == ROAD

max_km = st.slider("Khoảng cách tối đa (km)", min_value=1, max_value=20, key="max_km")

st.button(
    "🔍 Tìm photobooth", type="primary", width="stretch", on_click=on_search
)
# Chỉ hiện kết quả của đúng vị trí đã bấm tìm; đổi vị trí thì phải tìm lại.
searched = st.session_state.get("searched") == (user_lat, user_lon)

# ======================
# TÍNH KHOẢNG CÁCH
# ======================
df = load_data()
booths = list(zip(df["lat"], df["lon"]))

df["air_km"] = [haversine(user_lat, user_lon, lat, lon) for lat, lon in booths]

if searched and use_road:
    try:
        # Làm tròn ~10 m để các vị trí gần như trùng nhau dùng chung cache.
        road = road_distances(round(user_lat, 4), round(user_lon, 4), booths)
        df["road_km"] = pd.Series([km for km, _ in road], dtype=float)
        df["minutes"] = pd.Series([s for _, s in road], dtype=float) / 60
    except (requests.RequestException, ValueError, KeyError):
        st.warning("Không tính được đường đi lúc này, tạm dùng khoảng cách chim bay.")
        use_road = False

sort_col = "road_km" if searched and use_road else "air_km"
result = df[searched & (df[sort_col] <= max_km)].sort_values(sort_col).reset_index(drop=True)
result.insert(0, "STT", result.index + 1)
result["Chỉ đường"] = [
    f"https://www.google.com/maps/dir/{user_lat},{user_lon}/{lat},{lon}"
    for lat, lon in zip(result["lat"], result["lon"])
]

# ======================
# BẢN ĐỒ + KẾT QUẢ
# ======================
st.caption("Bấm vào bản đồ để đổi vị trí của bạn (ghim đỏ).")

markers = folium.FeatureGroup(name="markers")
folium.Marker(
    [user_lat, user_lon], tooltip="Vị trí của bạn", icon=folium.Icon(color="red")
).add_to(markers)
for name, lat, lon, km in result[["Tên", "lat", "lon", sort_col]].itertuples(index=False):
    folium.CircleMarker(
        [lat, lon],
        radius=7,
        color="#1f77b4",
        fill=True,
        fill_opacity=0.8,
        tooltip=folium.Tooltip(f"{name} – {km:.1f} km"),
    ).add_to(markers)

st_folium(
    folium.Map(location=[DEFAULT_LAT, DEFAULT_LON], zoom_start=13),
    key="map",
    center=(user_lat, user_lon),
    feature_group_to_add=markers,
    returned_objects=["last_clicked"],
    on_change=on_map_click,
    height=400,
    use_container_width=True,
)

if not searched:
    st.info("Chọn vị trí rồi bấm **🔍 Tìm photobooth** để xem kết quả.")
elif result.empty:
    st.info("❌ Không tìm thấy photobooth trong khoảng cách này")
else:
    st.success(f"✅ Tìm thấy {len(result)} photobooth")
    columns = ["STT", "Tên", "Quận / huyện"]
    columns += ["road_km", "minutes"] if use_road else ["air_km"]
    st.dataframe(
        result[columns + ["Địa chỉ", "Chỉ đường"]],
        width="stretch",
        hide_index=True,
        column_config={
            "STT": st.column_config.NumberColumn(width=45),
            "Tên": st.column_config.TextColumn(width=225),
            "Quận / huyện": st.column_config.TextColumn(width=100),
            "road_km": st.column_config.NumberColumn(
                "Đường đi (km)", format="%.2f", width=100
            ),
            "minutes": st.column_config.NumberColumn("Phút", format="%.0f", width=50),
            "air_km": st.column_config.NumberColumn("Chim bay (km)", format="%.2f"),
            "Địa chỉ": st.column_config.LinkColumn(
                "Google Maps", display_text="Xem quán", width=90
            ),
            "Chỉ đường": st.column_config.LinkColumn(display_text="Chỉ đường", width=80),
        },
    )
    if use_road:
        st.caption("Thời gian ước tính cho ô tô, chưa tính tắc đường.")
