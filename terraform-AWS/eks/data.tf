data "aws_caller_identity" "current" {}

data "aws_iam_session_context" "current" {
  arn = data.aws_caller_identity.current.arn
}

data "aws_availability_zones" "available" {
  state = "available"

  filter {
    name   = "opt-in-status"
    values = ["opt-in-not-required"]
  }
}

data "terraform_remote_state" "base" {
  backend = "s3"

  config = {
    bucket = "st-my-investment2-tfstate-635520162554-v2"
    key    = "base/terraform.tfstate"
    region = "eu-north-1"
  }
}
