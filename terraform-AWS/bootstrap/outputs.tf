output "state_bucket_name" {
  description = "S3 bucket name storing Terraform remote state."
  value       = aws_s3_bucket.tfstate.id
}

output "lock_table_name" {
  description = "DynamoDB table name used for Terraform state locking."
  value       = aws_dynamodb_table.tflocks.name
}
