variable "aws_region" {
  description = "AWS region to deploy resources"
  type        = string
  default     = "ap-northeast-1"
}

variable "project_name" {
  description = "Project name used as a prefix for resource names"
  type        = string
  default     = "zilliz-s3-upload"
}

variable "s3_bucket_name" {
  description = "Name of the S3 bucket that EC2 will upload to"
  type        = string
  default     = "wikipedia584802445152fr"
}

variable "instance_type" {
  description = "EC2 instance type"
  type        = string
  default     = "t3.micro"
}

variable "key_name" {
  description = "Name of an existing EC2 KeyPair to enable SSH access (leave empty to disable)"
  type        = string
  default     = ""
}

variable "vpc_id" {
  description = "VPC ID where the EC2 instance will be launched (leave empty to use default VPC)"
  type        = string
  default     = ""
}

variable "subnet_id" {
  description = "Subnet ID where the EC2 instance will be launched (leave empty to use default subnet)"
  type        = string
  default     = ""
}

variable "allowed_ssh_cidr" {
  description = "CIDR block allowed to SSH into the instance"
  type        = string
  default     = "0.0.0.0/0"
}

variable "root_volume_size" {
  description = "Root EBS volume size in GB"
  type        = number
  default     = 30
}
