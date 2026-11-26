# ORAN O-Cloud Must-Gather

Custom OpenShift must-gather image for troubleshooting ORAN O-Cloud Manager deployments, including O2IMS, ACM/MCE, and ProvisioningRequest-based cluster provisioning.

## What it collects

| Category | Resources |
|---|---|
| **Cluster** | ClusterVersion, Infrastructure, Nodes, ClusterOperators, Proxy |
| **ORAN O2IMS** | ProvisioningRequests, ClusterInstances, ClusterTemplates, NodeAllocationRequests, AllocatedNodes, HardwareTemplates, HardwareProfiles, FirmwareCatalogs (when installed) |
| **O-Cloud Manager** | Inventories, Locations, OCloudSites, ResourcePools, HardwarePlugins (when installed); collected independently of OLM subscriptions |
| **RHACM/MCE** | MultiClusterHub, MultiClusterEngine, ManagedClusters, ClusterDeployments, AgentClusterInstalls, InfraEnvs, NMStateConfigs, Agents, ClusterImageSets, AgentServiceConfig, Provisioning, ClusterManagementAddOns, ManagedClusterAddOns, ManifestWorks, KlusterletAddonConfigs, AddOnDeploymentConfigs |
| **OLM** | Subscriptions, ClusterServiceVersions, InstallPlans, CatalogSources, OperatorGroups |
| **Hive** | SelectorSyncSets, SyncSets, HiveConfigs |
| **Metal3/BMO** | BareMetalHosts, HardwareData, PreprovisioningImages, HostFirmwareSettings, HostFirmwareComponents, FirmwareSchemas, BMCEventSubscriptions |
| **GitOps/ArgoCD** | ArgoCD instances, Applications, ApplicationSets, AppProjects, GitOpsClusters, Placements, PlacementDecisions, ManagedClusterSetBindings, ManagedClusterSets |
| **Policies** | Policies, ClusterGroupUpgrades (TALM), ConfigurationPolicies, PlacementBindings, PolicySets, OperatorPolicies |
| **ProvisioningRequests** | Per-PR: ProvisioningRequest, ClusterInstance, ClusterDeployment, AgentClusterInstall, InfraEnv, Agents, NMStateConfigs, ManagedCluster, Policies, plus `hardware/` (NodeAllocationRequest, AllocatedNodes, and the BareMetalHosts they point at) |
| **CRDs** | Installed CRD definitions matched automatically to the types requested by the resource collectors |

For each namespace: pods (with current and previous logs, last 5000 lines, including init containers), configmaps, secrets (redacted), services, endpoints, routes, deployments, statefulsets, daemonsets, replicasets, jobs, cronjobs, and events.

Namespaced CR collections span all namespaces, including NMStateConfigs and ManifestWorks, regardless of the ProvisioningRequest filter. Resources are collected from the cluster where the gather runs; this does not connect to managed clusters. Missing optional APIs do not stop collection.

### Namespaces collected

| Namespace | Content |
|---|---|
| `oran-*` | Auto-discovered ORAN namespaces (oran-ocloud, oran-ocloud-clusters-sub, etc.) |
| O-Cloud Manager namespaces | Auto-discovered from `o-cloud-manager` / `oran-o2ims` subscriptions and Inventory CRs, including custom namespaces |
| `open-cluster-management` | ACM operator and controllers |
| `open-cluster-management-hub` | ACM hub controllers |
| `multicluster-engine` | MCE operator and controllers |
| `hive` | Hive controllers |
| `openshift-machine-api` | Metal3, Ironic, BMO pods and logs |
| `openshift-gitops` | ArgoCD server, application controller |
| `assisted-installer` | Assisted service |
| `ztp-*` | Auto-discovered ZTP namespaces |
| BMH pool namespaces | Auto-discovered from BareMetalHost locations (e.g., dell-xr8620t-pool) |
| PR cluster namespaces | Auto-discovered from ProvisioningRequests |

## Build

The image targets `linux/amd64` by default (what OpenShift hubs run), even when built on an arm64 Mac.

```bash
# linux/amd64 (default)
make build IMAGE_REPO=quay.io/bzhai/oran-must-gather
make push IMAGE_REPO=quay.io/bzhai/oran-must-gather

# linux/arm64 (e.g. to run natively on an Apple Silicon Mac); tagged <tag>-arm64
make build-arm64 IMAGE_REPO=quay.io/bzhai/oran-must-gather
make push-arm64 IMAGE_REPO=quay.io/bzhai/oran-must-gather

# any other platform
make build PLATFORM=linux/ppc64le
```

## Usage

```bash
# Collect all ProvisioningRequests and their associated clusters
oc adm must-gather --image=quay.io/bzhai/oran-must-gather:latest

# Save to a specific directory
oc adm must-gather --image=quay.io/bzhai/oran-must-gather:latest \
  --dest-dir=/tmp/oran-must-gather

# Collect only specific ProvisioningRequests
oc adm must-gather --image=quay.io/bzhai/oran-must-gather:latest \
  -- /usr/bin/gather --provisioning-requests=pr-sno171,pr-sno146
```

By default, all ProvisioningRequests are auto-discovered and collected along with their associated cluster resources. Use `--provisioning-requests` to limit the per-PR directories and associated namespace collection to specific ProvisioningRequests (comma-separated names). Global CR collections still include all requests and namespaces.

### Options

| Flag | Description |
|---|---|
| `--provisioning-requests=a,b` | Only collect the named ProvisioningRequests (and their clusters) |
| `--redfish` | Also query each BMH's BMC via Redfish (read-only GETs, see below) |
| `--include-secrets` | Include Secret values in plaintext. **Off by default**: values are replaced with `REDACTED` |

```bash
oc adm must-gather --image=quay.io/bzhai/ztp-must-gather:latest \
  -- /usr/bin/gather --provisioning-requests=pr1 --redfish
```

### Secrets

By default every namespace's secrets are written to `secrets-redacted.json` with all values replaced by `REDACTED` (names, types and keys are kept). This needs `jq` in the image; without it only a `secrets.txt` listing is written. Pass `--include-secrets` to get full `secrets.yaml` files, and treat the output as sensitive.

### Redfish collection (`--redfish`)

BareMetalHosts are located the way O-Cloud allocates them: the PR's NodeAllocationRequest (in the O-Cloud namespace, matched by PR name or `spec.clusterId`) is followed to its AllocatedNodes, whose `spec.hwMgrNodeNs`/`hwMgrNodeId` identify the BMH, usually in a hardware pool namespace such as `dell-xr8620t-pool` rather than the cluster namespace. BMHs found directly in the cluster namespace are queried as well. For each of these BareMetalHosts, the script reads `spec.bmc.address` and the BMC credentials secret and issues GET requests to the BMC. It requires the must-gather pod to be able to reach the BMC network and needs `jq`. Unreachable BMCs, non-Redfish BMCs (`ipmi://`, etc.) and missing credentials are skipped with a log message; failed requests are recorded in `redfish-errors.log`. TLS verification follows the BMH's `disableCertificateVerification`. Credentials are passed to curl via stdin and are never written to the output.

**Vendor neutrality.** No vendor-specific paths are hard-coded. Resources are located by following `@odata.id` links from the service root, system, manager and chassis, so BMCs that lay things out differently (Dell iDRAC, HPE iLO, ZT/Supermicro, sushy-tools, KubeVirt-Redfish) are all handled the same way:

- If the system path in the BMH address is wrong, the system is discovered from the `Systems` collection.
- If Basic auth is rejected (401/403), the script falls back to a Redfish session token and logs the session out afterwards.
- VirtualMedia is taken from the Manager and/or the System, whichever advertises it; `<manager>/VirtualMedia` and `<system>/VirtualMedia` are tried only if neither does.
- NICs are collected from both the System (`EthernetInterfaces`) and the Chassis (`NetworkAdapters`, `PCIeDevices`), since some BMCs expose them only in one place. Dell's OEM `DellNIC` is added when the system manufacturer is Dell.
- Log entries: the most recent 200 per log service (`RF_LOG_ENTRIES` to change). Handles BMCs that cap page size and return `nextLink` (Dell, newest-first), that list oldest-first (HPE, so the tail is requested with `$skip`), and that reject `$top` (retried without it).

Anything a BMC doesn't implement is simply absent from the output. Collected per host under `provisioning-requests/<pr>/redfish/<bmh>/`:

| Path | Content |
|---|---|
| `service-root.json`, `system.json` | Service root, ComputerSystem (power state, health, boot, BIOS version) |
| `bios.json`, `bios-settings.json` | BIOS attributes and pending BIOS settings |
| `secure-boot.json` | Secure Boot state |
| `ethernet-interfaces/`, `storage/` | System NIC and storage controller state |
| `chassis/` | Chassis, plus `<n>-network-adapters/`, `<n>-pcie-devices/`, `<n>-thermal`, `<n>-power`, `<n>-dell-nic/` |
| `manager.json` | BMC manager |
| `virtualmedia-manager/`, `virtualmedia-system/` | Virtual media (is the ISO still mounted?) |
| `manager-logservices/`, `system-logservices/` | Log services and the latest 200 entries (SEL, Lifecycle log, IML/IEL, etc.) |
| `firmware-inventory/`, `software-inventory/` | Firmware and software versions (first 100 components each) |
| `redfish-errors.log` | Failed requests (404s for unimplemented resources are normal) |

## Output structure

```
must-gather/
├── cluster-scoped/          # ClusterVersion, Nodes, ClusterOperators
├── oran/                    # O2IMS CRs (ProvisioningRequests, ClusterTemplates, etc.)
├── o-cloud-manager/         # Inventory, Location, OCloudSite, ResourcePool, HardwarePlugin
├── acm-mce/                 # RHACM/MCE CRs, NMStateConfigs, ManifestWorks, add-on configuration
├── olm/                     # Operator installation and upgrade CRs
├── hive/                    # Hive CRs
├── metal3/                  # Metal3/BMO CRs (all namespaces)
├── gitops/                  # ArgoCD, Applications, Placements
├── policies/                # Policies, TALM CGUs
├── assisted-service/        # Assisted-installer namespace resources
├── provisioning-requests/   # Per-ProvisioningRequest CRs and associated cluster resources
│   └── <pr-name>/
│       ├── provisioningrequest.yaml
│       ├── cluster-name.txt
│       ├── clusterinstance.yaml
│       ├── clusterdeployment.yaml
│       ├── agentclusterinstall.yaml
│       ├── infraenv.yaml
│       ├── agents.yaml
│       ├── baremetalhosts.yaml
│       ├── nmstateconfigs.yaml
│       ├── managedcluster.yaml
│       ├── hardware/        # NodeAllocationRequest, AllocatedNodes, and the BMHs they reference
│       ├── policies.yaml
│       └── redfish/<bmh>/   # only with --redfish
├── crds/                    # Relevant CRD definitions
└── namespaces/              # Per-namespace resources
    ├── oran-ocloud/
    ├── oran-ocloud-clusters-sub/
    ├── oran-ocloud-inventory-sub/
    ├── oran-ocloud-policies-sub/
    ├── open-cluster-management/
    ├── open-cluster-management-hub/
    ├── multicluster-engine/
    ├── hive/
    ├── openshift-machine-api/
    ├── openshift-gitops/
    ├── assisted-installer/
    ├── ztp-*/
    ├── <bmh-pool-ns>/
    └── <pr-cluster-ns>/
        ├── pods.yaml
        ├── pod-logs/
        │   ├── <pod>_<container>.log
        │   └── <pod>_<container>_previous.log
        ├── configmaps.yaml
        ├── secrets-redacted.json
        ├── services.yaml
        ├── endpoints.yaml
        ├── deployments.yaml
        ├── statefulsets.yaml
        ├── daemonsets.yaml
        ├── replicasets.yaml
        ├── jobs.yaml
        ├── cronjobs.yaml
        ├── routes.yaml
        ├── events.txt
        └── all-resources.txt
```

## Verification

Run the collector regression tests without a cluster using `python3 -m unittest discover -s tests -v`. Tests use a mocked `oc` and temporary output directories.
