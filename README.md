# agent-platform-lab

Reference build of a code-first agent platform on VCF/VKS, CPU only.
The first agent, `ns-helper`, is a read-only namespace helper built with LangChain/LangGraph.

```
GitHub Actions ──► ghcr.io/avnish80/agent-base        (all Python packages, built outside the lab)
                              │ FROM
GitLab demo/ns-helper ──► Tekton (yelb-vks) ──► Harbor 10.150.4.10/apps/ns-helper
                              │ writes the new tag
GitLab demo/ns-helper-config ──► Argo CD (org2-argo) ──► genai-cpu-01 / team-a
                                                              │ model calls
                                                       llm-cpu (llama.cpp, qwen3-4b)
```

## Layout

| Path | What it is | Where it ends up |
|---|---|---|
| `base-image/` | Dockerfile and approved package list | GHCR, built by `.github/workflows/base-image.yml` |
| `agents/ns-helper/` | Agent code, Dockerfile, smoke test | GitLab `demo/ns-helper` |
| `config/ns-helper/` | Deployment, Service, RBAC | GitLab `demo/ns-helper-config` |
| `platform/argocd/` | Cluster registration and the Argo CD app | Applied to the Supervisor |
| `platform/tekton/` | One manual build using the existing Task | Created on `yelb-vks` |
| `scripts/seed-gitlab.sh` | One-time push of the two GitLab repos | Run on the jump host |

## Why a base image

The lab can read the PyPI index but cannot download package files, and public mirrors are blocked too.
So packages are installed once, outside the lab, into a base image. Lab builds only add agent code.
This is also the production pattern: the platform team owns the approved framework versions.

## Stage 1: base image (GitHub)

1. Push this repo to GitHub. The `base-image` workflow builds the image, runs
   `agents/ns-helper/selftest.py` on it, and pushes `ghcr.io/<owner>/agent-base:0.1`.
2. Make the package public once: GitHub profile > Packages > `agent-base` > Package settings >
   Change visibility > Public. The lab pulls it without a login.

## Stage 2: GitLab repos (jump host)

```bash
git clone https://github.com/avnish80/agent-platform-lab.git && cd agent-platform-lab
GITLAB_USER=<user> GITLAB_TOKEN=<token> ./scripts/seed-gitlab.sh
```

The Tekton secrets `gitlab-app-token` and `gitlab-config-token` in the `ci` namespace must be able to
read `demo/ns-helper` and push to `demo/ns-helper-config`. A group access token on `demo` with the
Maintainer role and the `read_repository` and `write_repository` scopes covers every repo in the group.

## Stage 3: build (yelb-vks)

```bash
kubectl -n ci create -f platform/tekton/taskrun-ns-helper.yaml
kubectl -n ci get taskrun -w
```

The Task clones `demo/ns-helper`, builds on the base image, pushes to Harbor, and writes the tag into
`demo/ns-helper-config/deployment.yaml`.

## Stage 4: deploy (Supervisor, then genai-cpu-01)

```bash
kubectl apply -f platform/argocd/managedentity-genai-cpu-01.yaml
kubectl apply -f platform/argocd/app-ns-helper.yaml
```

Prerequisites on `genai-cpu-01`: the nodes trust the Harbor CA, namespace `team-a` exists with the
`harbor-pull` secret, and Argo CD can read the GitLab config repo.

## Try it

```bash
kubectl -n team-a port-forward svc/ns-helper 8080:80 &
curl -s localhost:8080/healthz
curl -s -m 300 localhost:8080/invoke -H 'Content-Type: application/json' \
  -d '{"question":"What is failing in my namespace?"}'
```

The first answer can take 20 to 40 seconds on CPU.

## What the agent can and cannot do

- Reads pods and Warning events in its own namespace through its ServiceAccount.
- Cannot change anything, and cannot read other namespaces.
- Calls llama.cpp directly for now. When the gateway route exists, change `LLM_BASE_URL` in
  `deployment.yaml` and add the team key; no code change.
