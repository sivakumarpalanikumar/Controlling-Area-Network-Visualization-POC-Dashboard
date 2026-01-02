import streamlit as st
import plotly.graph_objects as go

# -----------------------------
# Beginner-friendly helpers
# -----------------------------

# In classic CAN, "dominant" = 0, "recessive" = 1 (wired-AND bus)
DOMINANT = 0
RECESSIVE = 1

def int_to_bits(value: int, width: int):
    """Convert integer to list of bits (MSB first)."""
    return [(value >> (width - 1 - i)) & 1 for i in range(width)]

def bytes_to_bits(byte_list):
    bits = []
    for b in byte_list:
        bits.extend(int_to_bits(b, 8))
    return bits

def bit_stuff(bits):
    """
    CAN bit stuffing rule (simplified):
    After 5 consecutive identical bits, insert the opposite bit.
    Returns: stuffed_bits, stuffed_positions (indexes in stuffed stream)
    """
    if not bits:
        return [], []

    stuffed = [bits[0]]
    stuffed_positions = []
    count = 1

    for i in range(1, len(bits)):
        b = bits[i]
        prev = stuffed[-1]

        if b == prev:
            count += 1
        else:
            count = 1

        stuffed.append(b)

        # after appending the 5th identical bit, insert a stuff bit
        if count == 5:
            stuff_bit = 1 - b
            stuffed.append(stuff_bit)
            stuffed_positions.append(len(stuffed) - 1)
            count = 1  # reset count because stuff bit breaks the run

    return stuffed, stuffed_positions

def make_simple_can_data_frame_bits(can_id: int, data_bytes):
    """
    Super simplified CAN (11-bit) DATA frame bit layout (for learning visuals):
    SOF(1) + ID(11) + RTR(1=0 for data) + IDE(1=0) + r0(1=0)
    + DLC(4) + DATA(0..64 bits) + CRC(15 dummy) + CRCdel(1)
    + ACKslot(1) + ACKdel(1) + EOF(7) + IFS(3)
    """
    sof = [DOMINANT]
    ident = int_to_bits(can_id & 0x7FF, 11)

    rtr = [DOMINANT]     # 0 = data frame
    ide = [DOMINANT]     # 0 = standard ID
    r0  = [DOMINANT]     # reserved 0

    dlc = int_to_bits(len(data_bytes) & 0xF, 4)
    data = bytes_to_bits(data_bytes)

    # CRC here is dummy just for visualization (real CRC is a next step)
    crc = [RECESSIVE] * 15
    crc_delim = [RECESSIVE]

    # ACK slot: transmitter sends RECESSIVE, any receiver that got frame OK drives DOMINANT
    ack_slot = [RECESSIVE]
    ack_delim = [RECESSIVE]

    eof = [RECESSIVE] * 7
    ifs = [RECESSIVE] * 3

    bits = sof + ident + rtr + ide + r0 + dlc + data + crc + crc_delim + ack_slot + ack_delim + eof + ifs

    # Provide field boundaries for highlighting
    fields = []
    idx = 0
    def add_field(name, length):
        nonlocal idx
        fields.append((name, idx, idx + length))
        idx += length

    add_field("SOF", 1)
    add_field("ID(11)", 11)
    add_field("RTR", 1)
    add_field("IDE", 1)
    add_field("r0", 1)
    add_field("DLC(4)", 4)
    add_field("DATA", len(data))
    add_field("CRC(15) dummy", 15)
    add_field("CRC delim", 1)
    add_field("ACK slot", 1)
    add_field("ACK delim", 1)
    add_field("EOF(7)", 7)
    add_field("IFS(3)", 3)

    return bits, fields

def plot_bits_timeline(bits, title="Bit timeline", highlight_ranges=None, stuffed_positions=None):
    """
    Plot bits as a step function (NRZ-like).
    y=1 => recessive, y=0 => dominant
    """
    x = list(range(len(bits)))
    y = bits

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=x, y=y,
        mode="lines+markers",
        line_shape="hv",
        name="Bus level"
    ))

    # highlight stuffed bits
    if stuffed_positions:
        fig.add_trace(go.Scatter(
            x=stuffed_positions,
            y=[bits[i] for i in stuffed_positions],
            mode="markers",
            name="Stuff bits",
            marker=dict(symbol="x", size=10)
        ))

    # highlight ranges (fields)
    if highlight_ranges:
        for (name, start, end) in highlight_ranges:
            fig.add_vrect(
                x0=start - 0.5,
                x1=end - 0.5,
                opacity=0.15,
                line_width=0,
                annotation_text=name,
                annotation_position="top left"
            )

    fig.update_layout(
        title=title,
        xaxis_title="Bit index (time)",
        yaxis_title="Bus level (1=recessive, 0=dominant)",
        yaxis=dict(tickvals=[0, 1]),
        height=420
    )
    return fig

def arbitration(can_id_a: int, can_id_b: int):
    """
    Very simple 2-node arbitration demo using only 11-bit ID.
    Both transmit SOF(0) then ID bits.
    If a node sends recessive(1) but bus is dominant(0), it loses.
    Returns per-bit bus, and winner.
    """
    bits_a = [DOMINANT] + int_to_bits(can_id_a & 0x7FF, 11)
    bits_b = [DOMINANT] + int_to_bits(can_id_b & 0x7FF, 11)

    bus = []
    a_active = True
    b_active = True

    for i in range(len(bits_a)):
        a_bit = bits_a[i] if a_active else RECESSIVE
        b_bit = bits_b[i] if b_active else RECESSIVE

        # wired-AND: if anyone drives 0 -> bus 0 else 1
        bus_bit = DOMINANT if (a_bit == DOMINANT or b_bit == DOMINANT) else RECESSIVE
        bus.append(bus_bit)

        # losing condition: node sends 1 but sees 0
        if a_active and a_bit == RECESSIVE and bus_bit == DOMINANT:
            a_active = False
        if b_active and b_bit == RECESSIVE and bus_bit == DOMINANT:
            b_active = False

    winner = "A" if a_active and not b_active else "B" if b_active and not a_active else "Tie/Unknown"
    return bits_a, bits_b, bus, winner

# -----------------------------
# Streamlit UI
# -----------------------------

st.set_page_config(page_title="Beginner CAN Visualizer (POC)", layout="wide")
st.title("Beginner CAN Visualizer (POC)")

mode = st.sidebar.selectbox(
    "Choose concept to visualize",
    ["1) Data frame fields + IFS", "5) Bit stuffing + NRZ", "4) Bitwise arbitration (2 nodes)"]
)

st.sidebar.markdown("---")
st.sidebar.caption("Classic CAN idea used here: dominant=0, recessive=1")

if mode.startswith("1)"):
    st.subheader("1) Data frame, interframe space (IFS) — simplified learning view")

    can_id = st.number_input("Standard CAN ID (0 to 0x7FF)", min_value=0, max_value=0x7FF, value=0x123, step=1)
    dlc = st.slider("Data length (bytes)", min_value=0, max_value=8, value=2)

    # simple default data bytes
    data_bytes = []
    cols = st.columns(dlc if dlc > 0 else 1)
    for i in range(dlc):
        with cols[i]:
            data_bytes.append(st.number_input(f"Data[{i}] (0..255)", min_value=0, max_value=255, value=(i+1)*17, step=1))

    bits, fields = make_simple_can_data_frame_bits(can_id, data_bytes)

    st.write("This is a **simplified** CAN data frame layout for visualization. CRC is dummy here.")

    fig = plot_bits_timeline(bits, title="CAN frame bit timeline (simplified)", highlight_ranges=fields)
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Show field ranges"):
        for name, start, end in fields:
            st.write(f"**{name}**: bits [{start}..{end-1}] (length {end-start})")

elif mode.startswith("5)"):
    st.subheader("5) NRZ coding + Bit stuffing (classic CAN rule)")

    st.write("We’ll generate a frame bitstream, then apply **bit stuffing** and plot both.")

    can_id = st.number_input("Standard CAN ID (0 to 0x7FF)", min_value=0, max_value=0x7FF, value=0x321, step=1)
    dlc = st.slider("Data length (bytes)", min_value=0, max_value=8, value=4)

    data_bytes = []
    cols = st.columns(dlc if dlc > 0 else 1)
    for i in range(dlc):
        with cols[i]:
            data_bytes.append(st.number_input(f"Data[{i}] (0..255)", min_value=0, max_value=255, value=255 if i % 2 == 0 else 0, step=1))

    raw_bits, fields = make_simple_can_data_frame_bits(can_id, data_bytes)
    stuffed_bits, stuffed_positions = bit_stuff(raw_bits)

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            plot_bits_timeline(raw_bits, title="Raw (before stuffing) — NRZ bus level", highlight_ranges=fields),
            use_container_width=True
        )
    with c2:
        st.plotly_chart(
            plot_bits_timeline(stuffed_bits, title="After bit stuffing — stuffed bits marked (x)", stuffed_positions=stuffed_positions),
            use_container_width=True
        )

    st.info("Stuffed bits are inserted after **5 consecutive identical bits** (simplified rule).")

elif mode.startswith("4)"):
    st.subheader("4) Bitwise arbitration (2 nodes)")

    st.write("Lower CAN ID usually wins because dominant (0) overrides recessive (1).")

    c1, c2 = st.columns(2)
    with c1:
        can_id_a = st.number_input("Node A CAN ID", min_value=0, max_value=0x7FF, value=0x120, step=1)
    with c2:
        can_id_b = st.number_input("Node B CAN ID", min_value=0, max_value=0x7FF, value=0x121, step=1)

    bits_a, bits_b, bus, winner = arbitration(can_id_a, can_id_b)

    st.success(f"Winner (stays transmitting): **Node {winner}**")

    fig = go.Figure()
    x = list(range(len(bus)))

    fig.add_trace(go.Scatter(x=x, y=bits_a, mode="lines+markers", line_shape="hv", name="Node A bits"))
    fig.add_trace(go.Scatter(x=x, y=bits_b, mode="lines+markers", line_shape="hv", name="Node B bits"))
    fig.add_trace(go.Scatter(x=x, y=bus,    mode="lines+markers", line_shape="hv", name="Bus (wired-AND)"))

    fig.update_layout(
        title="Arbitration (SOF + 11-bit ID only)",
        xaxis_title="Bit index",
        yaxis_title="Level (1=recessive, 0=dominant)",
        yaxis=dict(tickvals=[0,1]),
        height=450
    )

    st.plotly_chart(fig, use_container_width=True)

    st.caption("Losing rule: if a node sends 1 but bus becomes 0, it loses arbitration immediately.")

st.sidebar.markdown("---")
st.sidebar.write("Next steps we can add: error frame types + fault confinement counters (TEC/REC).")
