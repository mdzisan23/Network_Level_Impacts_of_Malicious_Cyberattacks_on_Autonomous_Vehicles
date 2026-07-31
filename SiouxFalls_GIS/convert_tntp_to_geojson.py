from pathlib import Path
import re
import json

ROOT = Path(".")
NODE_FILE = ROOT / "SiouxFalls_node.tntp"
NET_FILE = ROOT / "SiouxFalls_net.tntp"
FLOW_FILE = ROOT / "SiouxFalls_flow.tntp"

OUT_NODES = ROOT / "siouxfalls_nodes.geojson"
OUT_LINKS = ROOT / "siouxfalls_links.geojson"


def clean_line(line):
    return line.split("~")[0].replace(";", " ").strip()


def numbers(line):
    return re.findall(r"-?\d+\.?\d*", line)


def read_nodes(path):
    nodes = {}

    with open(path, "r") as f:
        for line in f:
            line = clean_line(line)

            if not line:
                continue

            nums = numbers(line)

            if len(nums) >= 3:
                node_id = str(int(float(nums[0])))
                x = float(nums[1])
                y = float(nums[2])
                nodes[node_id] = {
                    "node_id": node_id,
                    "x": x,
                    "y": y
                }

    return nodes


def read_flow(path):
    flow = {}

    if not path.exists():
        return flow

    with open(path, "r") as f:
        for line in f:
            line = clean_line(line)

            if not line:
                continue

            if line.lower().startswith("from"):
                continue

            nums = numbers(line)

            if len(nums) >= 4:
                from_node = str(int(float(nums[0])))
                to_node = str(int(float(nums[1])))
                volume = float(nums[2])
                cost = float(nums[3])

                flow[(from_node, to_node)] = {
                    "benchmark_volume": volume,
                    "benchmark_cost": cost
                }

    return flow


def read_links(path, nodes, flow_data):
    links = []

    with open(path, "r") as f:
        for line in f:
            line = clean_line(line)

            if not line:
                continue

            if line.startswith("<"):
                continue

            nums = numbers(line)

            # TNTP link row:
            # init_node, term_node, capacity, length, free_flow_time, B, power, speed, toll, link_type
            if len(nums) >= 10:
                from_node = str(int(float(nums[0])))
                to_node = str(int(float(nums[1])))

                if from_node not in nodes or to_node not in nodes:
                    continue

                props = {
                    "edge_id": f"{from_node}_{to_node}",
                    "from_node": from_node,
                    "to_node": to_node,
                    "capacity": float(nums[2]),
                    "length": float(nums[3]),
                    "free_flow_time": float(nums[4]),
                    "B": float(nums[5]),
                    "power": float(nums[6]),
                    "speed_limit": float(nums[7]),
                    "toll": float(nums[8]),
                    "link_type": float(nums[9])
                }

                if (from_node, to_node) in flow_data:
                    props.update(flow_data[(from_node, to_node)])

                x1 = nodes[from_node]["x"]
                y1 = nodes[from_node]["y"]
                x2 = nodes[to_node]["x"]
                y2 = nodes[to_node]["y"]

                links.append({
                    "type": "Feature",
                    "properties": props,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [
                            [x1, y1],
                            [x2, y2]
                        ]
                    }
                })

    return links


def write_nodes_geojson(nodes, out_file):
    features = []

    for node in nodes.values():
        features.append({
            "type": "Feature",
            "properties": {
                "node_id": node["node_id"],
                "x": node["x"],
                "y": node["y"]
            },
            "geometry": {
                "type": "Point",
                "coordinates": [node["x"], node["y"]]
            }
        })

    geojson = {
        "type": "FeatureCollection",
        "features": features
    }

    with open(out_file, "w") as f:
        json.dump(geojson, f, indent=2)

    print(f"Saved: {out_file}")


def write_links_geojson(links, out_file):
    geojson = {
        "type": "FeatureCollection",
        "features": links
    }

    with open(out_file, "w") as f:
        json.dump(geojson, f, indent=2)

    print(f"Saved: {out_file}")


if __name__ == "__main__":
    nodes = read_nodes(NODE_FILE)
    flow_data = read_flow(FLOW_FILE)
    links = read_links(NET_FILE, nodes, flow_data)

    print(f"Nodes read: {len(nodes)}")
    print(f"Links read: {len(links)}")
    print(f"Flow records joined: {len(flow_data)}")

    write_nodes_geojson(nodes, OUT_NODES)
    write_links_geojson(links, OUT_LINKS)

    print("Done.")