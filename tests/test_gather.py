import base64
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest


GATHER = Path(__file__).resolve().parents[1] / "collection-scripts" / "gather"

# Installed APIs include both new collections and types omitted by the old
# hand-maintained CRD list. Each fixture includes the API's singular name.
CRDS = {
    "hardwaredata.metal3.io": "hardwaredata",
    "firmwarecatalogs.clcm.openshift.io": "firmwarecatalog",
    "manifestworks.work.open-cluster-management.io": "manifestwork",
    "placementbindings.policy.open-cluster-management.io": "placementbinding",
    "policysets.policy.open-cluster-management.io": "policyset",
    "operatorpolicies.policy.open-cluster-management.io": "operatorpolicy",
    "appprojects.argoproj.io": "appproject",
    "klusterletaddonconfigs.agent.open-cluster-management.io": "klusterletaddonconfig",
    "addondeploymentconfigs.addon.open-cluster-management.io": "addondeploymentconfig",
    "nmstateconfigs.agent-install.openshift.io": "nmstateconfig",
    "subscriptions.operators.coreos.com": "subscription",
    "clusterserviceversions.operators.coreos.com": "clusterserviceversion",
    "installplans.operators.coreos.com": "installplan",
    "catalogsources.operators.coreos.com": "catalogsource",
    "operatorgroups.operators.coreos.com": "operatorgroup",
    "applications.argoproj.io": "application",
    "applicationsets.argoproj.io": "applicationset",
    "placements.cluster.open-cluster-management.io": "placement",
    "configurationpolicies.policy.open-cluster-management.io": "configurationpolicy",
    "managedclusteraddons.addon.open-cluster-management.io": "managedclusteraddon",
    "multiclusterhubs.operator.open-cluster-management.io": "multiclusterhub",
    "agentserviceconfigs.agent-install.openshift.io": "agentserviceconfig",
    "inventories.ocloud.openshift.io": "inventory",
}

MOCK_OC = r'''
import base64
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
with open(os.environ["MOCK_OC_CALLS"], "a") as stream:
    stream.write(json.dumps(args) + "\n")
fixture = json.loads(Path(os.environ["MOCK_OC_FIXTURE"]).read_text())
resource = args[1]
if fixture.get("unavailable") or resource in fixture.get("fail", []):
    sys.exit(1)
output = args[args.index("-o") + 1] if "-o" in args else ""
if resource == "namespace":
    sys.exit(0)
if output.startswith("jsonpath="):
    if resource == "crds":
        for name, singular in fixture["crds"].items():
            plural, group = name.split(".", 1)
            print(name, plural, singular, group)
    elif resource == "subscriptions.operators.coreos.com":
        for package in ["o-cloud-manager", "oran-o2ims"]:
            if package in output:
                for namespace in fixture.get("subscriptions", {}).get(package, []):
                    print(namespace)
    elif resource == "inventories.ocloud.openshift.io":
        for namespace in fixture.get("inventory_namespaces", []):
            print(namespace)
    elif resource == "provisioningrequests":
        for name in fixture.get("pr_names", ["pr-unresolved"]):
            print(name)
    elif resource == "nodeallocationrequests":
        for name in fixture.get("nars", []):
            print(name)
    elif resource == "allocatednodes":
        for line in fixture.get("allocated_nodes", []):
            print(line)
    elif resource == "baremetalhost":
        print(fixture.get("bmh_by_name", {}).get(args[2], ""))
    elif resource == "provisioningrequest":
        print(fixture.get("pr_clusters", {}).get(args[2], ""))
    elif resource == "baremetalhosts" and "-n" in args:
        for line in fixture.get("bmh_lines", []):
            print(line)
    elif resource == "secret":
        creds = fixture.get("bmc_creds", {})
        key = "username" if "username" in output else "password"
        print(base64.b64encode(creds.get(key, "").encode()).decode())
elif output == "json" and resource == "secrets":
    print(json.dumps(fixture.get("secrets_json", {"items": []})))
elif output == "yaml":
    print("apiVersion: v1\nkind: List\nitems: []")
'''


class GatherTests(unittest.TestCase):
    def run_gather(self, extra_args=(), **fixture):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        mock = root / "oc"
        mock.write_text(f"#!{sys.executable}\n" + MOCK_OC)
        mock.chmod(0o755)
        fixture_file = root / "fixture.json"
        fixture_file.write_text(json.dumps({"crds": CRDS, **fixture}))
        calls_file = root / "calls.jsonl"
        output = root / "output"
        env = {
            **os.environ,
            "PATH": str(root) + os.pathsep + os.environ["PATH"],
            "PROVISIONING_REQUESTS": "",
            "MOCK_OC_FIXTURE": str(fixture_file),
            "MOCK_OC_CALLS": str(calls_file),
        }
        result = subprocess.run(
            ["bash", str(GATHER), *extra_args, str(output)],
            env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = [json.loads(line) for line in calls_file.read_text().splitlines()]
        return output, calls, result.stdout

    def test_global_collections_and_crds_without_subscription(self):
        output, calls, log = self.run_gather()
        expected = {
            "metal3/hardwaredata.yaml",
            "oran/firmwarecatalogs.yaml",
            "acm-mce/manifestworks.yaml",
            "acm-mce/klusterletaddonconfigs.yaml",
            "acm-mce/addondeploymentconfigs.yaml",
            "acm-mce/nmstateconfigs.yaml",
            "policies/placementbindings.yaml",
            "policies/policysets.yaml",
            "policies/operatorpolicies.yaml",
            "gitops/appprojects.yaml",
            "o-cloud-manager/inventories.yaml",
            "o-cloud-manager/locations.yaml",
            "o-cloud-manager/ocloudsites.yaml",
            "o-cloud-manager/resourcepools.yaml",
            "o-cloud-manager/hardwareplugins.yaml",
        }
        expected.update(f"olm/{name}.yaml" for name in (
            "subscriptions", "clusterserviceversions", "installplans",
            "catalogsources", "operatorgroups",
        ))
        for name in expected:
            self.assertIn("kind: List", (output / name).read_text(), name)
        self.assertIn("Could not resolve cluster name", log)
        for resource in ("nmstateconfigs.agent-install.openshift.io",
                         "manifestworks.work.open-cluster-management.io",
                         "multiclusterhub", "multiclusterengine"):
            self.assertIn(["get", resource, "-A", "-o", "yaml"], calls)
        self.assertIn(["get", "managedclusters", "-o", "yaml"], calls)
        self.assertEqual(
            {path.name for path in (output / "crds").iterdir()},
            {name + ".yaml" for name in CRDS},
        )
        # YAML + wide collection of the same type must not fetch its CRD twice.
        self.assertEqual(sum(call[1] == "crds" for call in calls), 1)
        for name in CRDS:
            self.assertEqual(calls.count(["get", "crd/" + name, "-o", "yaml"]), 1)

    def test_operator_aliases_and_manual_inventory_namespaces(self):
        output, calls, _ = self.run_gather(
            subscriptions={
                "o-cloud-manager": ["custom-one", "custom-two"],
                "oran-o2ims": ["legacy-operator"],
            },
            inventory_namespaces=["custom-one", "manual-install"],
        )
        for namespace in ("custom-one", "custom-two", "legacy-operator", "manual-install"):
            self.assertTrue((output / "namespaces" / namespace / "pods.yaml").is_file())
            self.assertEqual(calls.count(["get", "namespace", namespace]), 1)

    def test_missing_optional_apis_and_subscription_do_not_stop_collection(self):
        output, _, log = self.run_gather(
            fail=["subscriptions.operators.coreos.com", "firmwarecatalogs.clcm.openshift.io",
                  "hardwareplugins.clcm.openshift.io", "operatorpolicies.policy.open-cluster-management.io"],
            inventory_namespaces=["manual-install"],
        )
        self.assertTrue((output / "namespaces/manual-install/pods.yaml").is_file())
        self.assertIn("kind: List", (output / "o-cloud-manager/inventories.yaml").read_text())
        self.assertIn("kind: List", (output / "olm/installplans.yaml").read_text())
        self.assertIn("finished successfully", log)

    def test_unavailable_apis_and_unrelated_crds(self):
        output, _, log = self.run_gather(unavailable=True)
        self.assertEqual(list((output / "crds").iterdir()), [])
        self.assertIn("finished successfully", log)
        output, _, _ = self.run_gather(crds={
            "inventoriesXocloud.openshift.io": "inventoryXocloud",
            "appprojects.other.example.com": "appproject",
            "unrelateds.example.com": "unrelated",
        })
        self.assertEqual(list((output / "crds").iterdir()), [])


    def test_secrets_are_redacted_by_default(self):
        secrets = {"items": [{
            "metadata": {"name": "bmc-secret", "namespace": "cl1", "annotations": {
                "kubectl.kubernetes.io/last-applied-configuration": "password=hunter2"}},
            "type": "Opaque",
            "data": {"username": "cm9vdA==", "password": "aHVudGVyMg=="},
        }]}
        output, calls, _ = self.run_gather(
            pr_names=["pr-ok"], pr_clusters={"pr-ok": "cl1"}, secrets_json=secrets)
        text = (output / "namespaces/cl1/secrets-redacted.json").read_text()
        self.assertIn("bmc-secret", text)
        self.assertIn("REDACTED", text)
        for leaked in ("aHVudGVyMg==", "cm9vdA==", "hunter2"):
            self.assertNotIn(leaked, text)
        self.assertFalse((output / "namespaces/cl1/secrets.yaml").exists())
        self.assertNotIn(["get", "secrets", "-n", "cl1", "-o", "yaml"], calls)

        output, calls, _ = self.run_gather(extra_args=["--include-secrets"],
            pr_names=["pr-ok"], pr_clusters={"pr-ok": "cl1"})
        self.assertIn(["get", "secrets", "-n", "cl1", "-o", "yaml"], calls)

    def test_invalid_names_are_ignored(self):
        output, calls, log = self.run_gather(
            extra_args=["--provisioning-requests=../evil,pr-ok"],
            pr_clusters={"pr-ok": "cl1", "../evil": "../../escape"})
        self.assertIn("invalid ProvisioningRequest name: ../evil", log)
        self.assertTrue((output / "provisioning-requests/pr-ok/cluster-name.txt").is_file())
        self.assertFalse((output.parent / "evil").exists())
        output, _, log = self.run_gather(
            pr_names=["pr-bad"], pr_clusters={"pr-bad": "../../escape"})
        self.assertIn("invalid cluster name", log)
        self.assertFalse((output / "provisioning-requests/pr-bad/cluster-name.txt").exists())

    def test_redfish_discovery_session_auth_and_failure_isolation(self):
        server, state = start_fake_bmc()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        bmh = [
            # Wrong system path in the address: must fall back to discovery.
            f"bmh1\tredfish+http://127.0.0.1:{port}/redfish/v1/Systems/wrong\tbmc-secret\ttrue",
            "bmh2\tipmi://10.0.0.1\tbmc-secret\tfalse",
            # Unreachable BMC must not block the next host.
            "bmh3\tredfish+http://127.0.0.1:1/redfish/v1/Systems/1\tbmc-secret\ttrue",
            f"bmh4\tredfish+http://127.0.0.1:{port}/redfish/v1/Systems/1\tbmc-secret\ttrue",
        ]
        output, _, log = self.run_gather(
            extra_args=["--redfish"], pr_names=["pr-ok"], pr_clusters={"pr-ok": "cl1"},
            bmh_lines=bmh, bmc_creds={"username": "root", "password": 'p"w\\d'})
        self.assertIn("finished successfully", log)
        base = output / "provisioning-requests/pr-ok/redfish"
        for host in ("bmh1", "bmh4"):
            self.assertEqual(json.loads((base / host / "system.json").read_text())["Manufacturer"], "HPE")
            self.assertTrue((base / host / "virtualmedia-system/1.json").is_file())
            self.assertTrue((base / host / "chassis/1-network-adapters/1.json").is_file())
            self.assertTrue((base / host / "system-logservices/1-entries.json").is_file())
            self.assertTrue((base / host / "bios-settings.json").is_file())
        self.assertFalse((base / "bmh2" / "system.json").exists())
        self.assertIn("HTTP 000", (base / "bmh3" / "redfish-errors.log").read_text())
        self.assertEqual(state["deleted"], ["/redfish/v1/SessionService/Sessions/9"] * 2)
        for path in output.rglob("*"):
            if path.is_file():
                self.assertNotIn('p"w\\d', path.read_text(errors="ignore"), path)
                self.assertNotIn("tok123", path.read_text(errors="ignore"), path)

    def test_redfish_is_off_by_default(self):
        server, state = start_fake_bmc()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        output, _, _ = self.run_gather(
            pr_names=["pr-ok"], pr_clusters={"pr-ok": "cl1"},
            bmh_lines=[f"bmh1\tredfish+http://127.0.0.1:{port}/redfish/v1/Systems/1\tbmc-secret\ttrue"],
            bmc_creds={"username": "root", "password": "x"})
        self.assertEqual(state["requests"], 0)
        self.assertFalse((output / "provisioning-requests/pr-ok/redfish").exists())


    def test_redfish_follows_allocated_nodes_to_the_hardware_pool_namespace(self):
        server, state = start_fake_bmc()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        bmh = f"node1\tredfish+http://127.0.0.1:{port}/redfish/v1/Systems/1\tbmc-secret\ttrue"
        output, calls, log = self.run_gather(
            extra_args=["--redfish"], pr_names=["pr-ok"], pr_clusters={"pr-ok": "cl1"},
            nars=["pr-ok"],
            allocated_nodes=["oran-ocloud\tcl1-pool-node1\tpool\tnode1",
                             "oran-ocloud\tcl1-bad\t../x\t../y"],
            bmh_by_name={"node1": bmh},
            bmc_creds={"username": "root", "password": 'p"w\\d'})
        self.assertIn("finished successfully", log)
        hw = output / "provisioning-requests/pr-ok/hardware"
        for name in ("nodeallocationrequest_pr-ok.yaml", "allocatednode_cl1-pool-node1.yaml",
                     "baremetalhost_pool_node1.yaml", "allocatednode_cl1-bad.yaml"):
            self.assertTrue((hw / name).is_file(), name)
        self.assertEqual(len(list(hw.glob("baremetalhost_*"))), 1)
        self.assertIn(["get", "baremetalhost", "node1", "-n", "pool", "-o", "yaml"], calls)
        self.assertEqual(json.loads(
            (output / "provisioning-requests/pr-ok/redfish/node1/system.json").read_text())["Manufacturer"], "HPE")
        self.assertEqual(len(state["deleted"]), 1)

        # Without --redfish the hardware is still collected, but no BMC is contacted.
        state["requests"] = 0
        output, _, _ = self.run_gather(
            pr_names=["pr-ok"], pr_clusters={"pr-ok": "cl1"}, nars=["pr-ok"],
            allocated_nodes=["oran-ocloud\tcl1-pool-node1\tpool\tnode1"], bmh_by_name={"node1": bmh})
        self.assertTrue((output / "provisioning-requests/pr-ok/hardware/baremetalhost_pool_node1.yaml").is_file())
        self.assertEqual(state["requests"], 0)


def start_fake_bmc():
    """An HPE-style BMC: Basic auth rejected, session tokens accepted, links with trailing slashes."""
    def coll(path, ids):
        return {"Members": [{"@odata.id": f"{path}/{i}"} for i in ids]}
    data = {
        "/redfish/v1/": {"Systems": {"@odata.id": "/redfish/v1/Systems/"},
                         "Managers": {"@odata.id": "/redfish/v1/Managers/"},
                         "Chassis": {"@odata.id": "/redfish/v1/Chassis/"}},
        "/redfish/v1/Systems/": coll("/redfish/v1/Systems", ["1"]),
        "/redfish/v1/Systems/1": {
            "Manufacturer": "HPE", "Bios": {"@odata.id": "/redfish/v1/Systems/1/Bios/"},
            "VirtualMedia": {"@odata.id": "/redfish/v1/Systems/1/VirtualMedia"},
            "LogServices": {"@odata.id": "/redfish/v1/Systems/1/LogServices"},
            "Links": {"ManagedBy": [{"@odata.id": "/redfish/v1/Managers/1"}]}},
        "/redfish/v1/Systems/1/Bios/": {"@Redfish.Settings": {
            "SettingsObject": {"@odata.id": "/redfish/v1/Systems/1/Bios/Settings/"}}},
        "/redfish/v1/Systems/1/Bios/Settings/": {"Attributes": {}},
        "/redfish/v1/Systems/1/VirtualMedia": coll("/redfish/v1/Systems/1/VirtualMedia", ["2"]),
        "/redfish/v1/Systems/1/VirtualMedia/2": {"Inserted": False},
        "/redfish/v1/Systems/1/LogServices": coll("/redfish/v1/Systems/1/LogServices", ["IML"]),
        "/redfish/v1/Systems/1/LogServices/IML": {
            "Entries": {"@odata.id": "/redfish/v1/Systems/1/LogServices/IML/Entries"}},
        "/redfish/v1/Systems/1/LogServices/IML/Entries": {"Members": [{"Message": "m"}]},
        "/redfish/v1/Managers/": coll("/redfish/v1/Managers", ["1"]),
        "/redfish/v1/Managers/1": {},
        "/redfish/v1/Chassis/": coll("/redfish/v1/Chassis", ["1"]),
        "/redfish/v1/Chassis/1": {"@odata.id": "/redfish/v1/Chassis/1",
                                  "NetworkAdapters": {"@odata.id": "/redfish/v1/Chassis/1/NetworkAdapters"}},
        "/redfish/v1/Chassis/1/NetworkAdapters": coll("/redfish/v1/Chassis/1/NetworkAdapters", ["A"]),
        "/redfish/v1/Chassis/1/NetworkAdapters/A": {"Model": "E810"},
    }
    state = {"deleted": [], "requests": 0}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            state["requests"] += 1
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if body == {"UserName": "root", "Password": 'p"w\\d'}:
                self.send_response(201)
                self.send_header("X-Auth-Token", "tok123")
                self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}"
                                             "/redfish/v1/SessionService/Sessions/9")
            else:
                self.send_response(401)
            self.end_headers()

        def do_DELETE(self):
            state["deleted"].append(self.path)
            self.send_response(200)
            self.end_headers()

        def do_GET(self):
            state["requests"] += 1
            path = self.path.split("?")[0]
            if self.headers.get("X-Auth-Token") != "tok123":
                self.send_response(401)
                self.end_headers()
            elif path in data:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(data[path]).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, state


if __name__ == "__main__":
    unittest.main()
