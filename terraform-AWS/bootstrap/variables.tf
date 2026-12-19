variable "aws_region" {
  description = "AWS region for the Terraform remote state bucket and DynamoDB lock table."
  type        = string
  default     = "eu-north-1"
}

variable "state_bucket_name" {
  description = "Globally unique S3 bucket name for Terraform remote state."
  type        = string
  default     = "st-my-investment2-tfstate-635520162554-v2"
}

variable "lock_table_name" {
  description = "DynamoDB table name for Terraform state locking."
  type        = string
  default     = "st-my-investment2-tflocks"
}
