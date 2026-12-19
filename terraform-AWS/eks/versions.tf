terraform {
  required_version = ">= 1.5.7, < 2.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  backend "s3" {
    bucket         = "st-my-investment2-tfstate-635520162554-v2"
    key            = "eks/portfolio-dev/terraform.tfstate"
    region         = "eu-north-1"
    dynamodb_table = "st-my-investment2-tflocks"
    encrypt        = true
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project   = "st-my-investment2"
      ManagedBy = "terraform"
      Stack     = "eks"
      Cluster   = var.cluster_name
    }
  }
}
