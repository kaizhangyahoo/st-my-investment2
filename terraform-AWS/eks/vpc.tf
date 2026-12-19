resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Name = "${var.cluster_name}-vpc"
  }
}

# Lock down the VPC default security group (no ingress or egress).
resource "aws_default_security_group" "default" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "${var.cluster_name}-default-sg-unused"
  }
}

# Two public subnets across two AZs (no NAT Gateway to avoid hourly cost).
resource "aws_subnet" "public" {
  count = 2

  vpc_id                  = aws_vpc.main.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, count.index)
  availability_zone       = data.aws_availability_zones.available.names[count.index]
  map_public_ip_on_launch = true

  tags = {
    Name                                        = "${var.cluster_name}-public-${count.index + 1}"
    "kubernetes.io/role/elb"                    = "1"
    "kubernetes.io/cluster/${var.cluster_name}" = "shared"
  }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "${var.cluster_name}-igw"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = {
    Name = "${var.cluster_name}-public-rt"
  }
}

resource "aws_route_table_association" "public" {
  count = length(aws_subnet.public)

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

# Additional security group attached to the EKS control plane.
# EKS also creates and manages a cluster primary security group for
# control-plane <-> node communication.
resource "aws_security_group" "eks_cluster" {
  name        = "${var.cluster_name}-eks-cluster-sg"
  description = "Tight additional security group for ${var.cluster_name} EKS cluster control plane."
  vpc_id      = aws_vpc.main.id

  tags = {
    Name = "${var.cluster_name}-eks-cluster-sg"
  }
}

resource "aws_vpc_security_group_ingress_rule" "eks_api_allowed_cidr" {
  security_group_id = aws_security_group.eks_cluster.id
  description       = "Allow HTTPS Kubernetes API access from allowed_cidr only."
  cidr_ipv4         = var.allowed_cidr
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_egress_rule" "eks_cluster_all_outbound" {
  security_group_id = aws_security_group.eks_cluster.id
  description       = "Allow outbound traffic from EKS control plane."
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "-1"
}
