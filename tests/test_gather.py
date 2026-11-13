import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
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
        print("pr-unresolved")
elif output == "yaml":
    print("apiVersion: v1\nkind: List\nitems: []")
'''


class GatherTests(unittest.TestCase):
    def run_gather(self, **fixture):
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
            ["bash", str(GATHER), str(output)],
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


if __name__ == "__main__":
    unittest.main()
