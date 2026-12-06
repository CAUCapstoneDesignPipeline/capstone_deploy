variable "project_id" {
  type    = string
  default = "capsnote"
}

variable "project_number" {
  type    = string
  default = "169516793433"
}

variable "zone" {
  type    = string
  default = "asia-northeast3-a"
  validation {
    condition     = contains(["asia-northeast3-a", "asia-northeast3-b", "asia-northeast3-c"], var.zone)
    error_message = "Use a Seoul zone after checking capacity and quota."
  }
}

variable "app_machine_type" {
  type    = string
  default = "e2-standard-2"
  validation {
    condition     = contains(["e2-standard-2", "e2-standard-4"], var.app_machine_type)
    error_message = "Use the reviewed 2/8 or 4/16 vCPU/GiB size."
  }
}

variable "app_image" {
  description = "Exact reviewed Ubuntu 24.04 amd64 image. Family aliases are forbidden."
  type        = string
  validation {
    condition     = can(regex("^projects/ubuntu-os-cloud/global/images/ubuntu-2404-noble-amd64-v[0-9]+$", var.app_image))
    error_message = "Resolve the exact dated Ubuntu 24.04 amd64 image after API activation; do not use a family."
  }
}

variable "db_tier" {
  type    = string
  default = "db-custom-1-3840"
  validation {
    condition     = contains(["db-custom-1-3840", "db-custom-2-7680", "db-custom-4-15360"], var.db_tier)
    error_message = "Use the 1/3.75 vCPU/GiB baseline; larger reviewed sizes require a revised budget."
  }
}

variable "db_availability_type" {
  description = "ZONAL preserves the agreed MVP; REGIONAL is an explicitly costed HA option."
  type        = string
  default     = "ZONAL"
  validation {
    condition     = contains(["ZONAL", "REGIONAL"], var.db_availability_type)
    error_message = "Expected ZONAL or REGIONAL."
  }
}

variable "db_disk_size_gb" {
  description = "Confirm source DB/index/WAL size before the migration; disks cannot shrink."
  type        = number
  default     = 50
  validation {
    condition     = var.db_disk_size_gb >= 50 && var.db_disk_size_gb <= 500 && floor(var.db_disk_size_gb) == var.db_disk_size_gb
    error_message = "SQL disk must be 50..500 GiB. Re-review the cost if changed."
  }
}

variable "github_federation_enabled" {
  description = "Enable GitHub Actions workload identity federation for the release workflow of capstone_deploy."
  type        = bool
  default     = false
}

variable "notification_email" {
  description = "Optional during review; required and delivery-tested before serving production traffic."
  type        = string
  default     = null
  nullable    = true
}

locals {
  prefix = "capsnote-prod"
  region = "asia-northeast3"
  # GitHub REST metadata verified 2026-10-30. Names also bind reusable workflow refs.
  github_owner_id = "324880339"
  github_owner    = "CAUCapstoneDesignPipeline"
  github_repos = {
    be  = { id = "1397266620", name = "capstone_code_BE", registry = "capstone-be" }
    web = { id = "1397258129", name = "capstone_code_FE", registry = "capstone-web" }
  }
  # Automatic image-only release (gcp-cd.yml on a main push). UNCONFIGURED never matches a job_workflow_ref.
  cd_workflow = "${local.github_owner}/capstone_code_BE/.github/workflows/gcp-cd-reusable.yml@${var.app_cd_workflow_sha}"
  # Automatic AI release (AI gcp-cd.yml on a develop push). UNCONFIGURED never matches.
  ai_cd_workflow = "${local.github_owner}/capstone_code_BE/.github/workflows/gcp-ai-cd-reusable.yml@${var.ai_cd_workflow_sha}"
  secret_ids     = toset(["db-password", "jwt-secret", "google-client-secret", "allowed-emails"])
  # The single release workflow of the deploy repository. Its main branch is protected and holds only deploy
  # code, so the branch itself is the reviewed pin: no commit SHA to move when the tool changes.
  release_workflow = "${local.github_owner}/capstone_deploy/.github/workflows/release.yml@refs/heads/main"
}


variable "app_cd_workflow_sha" {
  description = "Reviewed immutable BE commit of gcp-cd-reusable.yml for the automatic release; UNCONFIGURED disables it."
  type        = string
  default     = "UNCONFIGURED"
  validation {
    condition     = var.app_cd_workflow_sha == "UNCONFIGURED" || can(regex("^[a-f0-9]{40}$", var.app_cd_workflow_sha))
    error_message = "Automatic release pin must be a full commit SHA or UNCONFIGURED."
  }
}
variable "ai_cd_workflow_sha" {
  description = "Reviewed immutable BE commit of gcp-ai-cd-reusable.yml for the automatic AI release; UNCONFIGURED disables it."
  type        = string
  default     = "UNCONFIGURED"
  validation {
    condition     = var.ai_cd_workflow_sha == "UNCONFIGURED" || can(regex("^[a-f0-9]{40}$", var.ai_cd_workflow_sha))
    error_message = "Automatic AI release pin must be a full commit SHA or UNCONFIGURED."
  }
}

variable "legacy_cd_enabled" {
  description = "Transitional: also trust the commit-pinned gcp-cd workflows (app_cd_workflow_sha, ai_cd_workflow_sha)."
  type        = bool
  default     = false
}
