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
| **ProvisioningRequests** | Per-PR: ProvisioningRequest, ClusterInstance, ClusterDeployment, AgentClusterInstall, InfraEnv, Agents, BMH, NMStateConfigs, NodeAllocationRequests, ManagedCluster, Policies |
| **CRDs** | Installed CRD definitions matched automatically to the types requested by the resource collectors |

For each namespace: pods (with current and previous logs, last 5000 lines, including init containers), configmaps, secrets, services, endpoints, routes, deployments, statefulsets, daemonsets, replicasets, jobs, cronjobs, and events.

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
│       ├── nodeallocationrequests.yaml
│       └── policies.yaml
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
        ├── secrets.yaml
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
