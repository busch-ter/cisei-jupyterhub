from ipyleaflet import Map, Marker, Polyline

def create_map(geo, center=(-25.43, -49.27), zoom=12):
    m = Map(center=center, zoom=zoom)

    tx = None
    rx = None
    line = None

    def handle_click(**kwargs):
        nonlocal tx, rx, line

        if kwargs.get("type") != "click":
            return

        latlng = kwargs.get("coordinates")

        # TX
        if tx is None:
            tx = latlng
            m.add_layer(Marker(location=tx))
            print("TX:", tx)
            return

        # RX
        if rx is None:
            rx = latlng
            m.add_layer(Marker(location=rx))
            print("RX:", rx)

            # remove linha anterior
            if line is not None:
                m.remove_layer(line)

            # desenha linha
            line = Polyline(
                locations=[tx, rx],
                color="red",
                weight=3
            )
            m.add_layer(line)

            geo.link(tuple(tx), tuple(rx))
            return

        # RESET
        tx = None
        rx = None

        if line is not None:
            m.remove_layer(line)
            line = None

        m.clear_layers()
        print("RESET")

    m.on_interaction(handle_click)

    return m
    return m