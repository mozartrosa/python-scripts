import boto3
from botocore.exceptions import ClientError
import time
import os

# --- Configuration Variables ---
AMI_ID = 'ami-00ca32bbc84273381'  # Example: Ubuntu Server 20.04 LTS (HVM) in us-east-1
INSTANCE_TYPE = 't2.micro'
KEY_NAME = 'ec2-python-keypair'      # New key pair name to be created
REGION = 'us-east-1'
INSTANCE_NAME = 'EC2-Python-Instance'
SECURITY_GROUP_NAME = 'EC2-Python-SG'
KEY_FILE_PATH = f'./{KEY_NAME}.pem'  # Path to save the private key file

# --- AWS Client Initialization ---
ec2_client = boto3.client('ec2', region_name=REGION)

def create_key_pair():
    """
    Creates a new key pair and saves the private key to a local file.
    Returns the Key Pair name.
    """
    try:
        # Check if the key pair already exists
        ec2_client.describe_key_pairs(KeyNames=[KEY_NAME])
        print(f"Key pair '{KEY_NAME}' already exists. Using existing one.")
        return KEY_NAME
    except ClientError as e:
        if 'InvalidKeyPair.NotFound' in str(e):
            print(f"Key pair '{KEY_NAME}' not found. Creating a new one...")
            
            # Create the key pair
            key_pair = ec2_client.create_key_pair(KeyName=KEY_NAME)
            private_key_material = key_pair['KeyMaterial']
            
            # Save the private key to a file with restricted permissions
            with open(KEY_FILE_PATH, 'w') as key_file:
                key_file.write(private_key_material)
            
            # Change file permissions to be read-only for the owner
            os.chmod(KEY_FILE_PATH, 0o400)
            
            print(f"Key pair '{KEY_NAME}' created and saved to {KEY_FILE_PATH}")
            return KEY_NAME
        else:
            print(f"An error occurred while checking for the key pair: {e}")
            return None

def create_security_group():
    """
    Creates a new security group and adds SSH and HTTP ingress rules.
    Returns the Security Group ID.
    """
    try:
        # Get the default VPC ID
        default_vpc = ec2_client.describe_vpcs(
            Filters=[{'Name': 'isDefault', 'Values': ['true']}]
        )['Vpcs'][0]['VpcId']
        print(f"Default VPC ID found: {default_vpc}")
    except IndexError:
        print("Could not find the default VPC. Please specify a VPC ID manually.")
        return None

    try:
        # Create the security group
        print(f"Creating security group '{SECURITY_GROUP_NAME}'...")
        response = ec2_client.create_security_group(
            GroupName=SECURITY_GROUP_NAME,
            Description='Security group created by Boto3 script',
            VpcId=default_vpc
        )
        security_group_id = response['GroupId']
        print(f"Security Group created with ID: {security_group_id}")

        # Add inbound rules for SSH (port 22) and HTTP (port 80)
        print("Adding inbound rules for SSH (22) and HTTP (80) traffic...")
        ec2_client.authorize_security_group_ingress(
            GroupId=security_group_id,
            IpPermissions=[
                {
                    'IpProtocol': 'tcp',
                    'FromPort': 22,
                    'ToPort': 22,
                    'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                },
                {
                    'IpProtocol': 'tcp',
                    'FromPort': 80,
                    'ToPort': 80,
                    'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                }
            ]
        )
        print("Inbound rules added successfully.")
        return security_group_id

    except ClientError as e:
        if e.response['Error']['Code'] == 'InvalidGroup.Duplicate':
            print(f"Security group '{SECURITY_GROUP_NAME}' already exists. Retrieving its ID.")
            response = ec2_client.describe_security_groups(GroupNames=[SECURITY_GROUP_NAME])
            return response['SecurityGroups'][0]['GroupId']
        else:
            print(f"An error occurred while creating the security group: {e}")
            return None

def create_ec2_instance(key_name, sg_id):
    """
    Creates a new EC2 instance with the specified key pair and security group.
    """
    try:
        print(f"Creating a new EC2 instance named '{INSTANCE_NAME}' with key '{key_name}' and security group '{sg_id}'...")
        response = ec2_client.run_instances(
            ImageId=AMI_ID,
            MinCount=1,
            MaxCount=1,
            InstanceType=INSTANCE_TYPE,
            KeyName=key_name,  # Use the dynamically created key pair name
            SecurityGroupIds=[sg_id],
            TagSpecifications=[
                {
                    'ResourceType': 'instance',
                    'Tags': [
                        {
                            'Key': 'Name',
                            'Value': INSTANCE_NAME
                        },
                    ]
                },
            ]
        )
        
        instance_id = response['Instances'][0]['InstanceId']
        print(f"Created instance with ID: {instance_id}")

        print("Waiting for the instance to be in the running state...")
        waiter = ec2_client.get_waiter('instance_running')
        waiter.wait(InstanceIds=[instance_id])
        print("Instance is now running.")
        
        # Give AWS a moment to update the public IP
        time.sleep(10)

        instance_info = ec2_client.describe_instances(InstanceIds=[instance_id])
        public_ip = instance_info['Reservations'][0]['Instances'][0]['PublicIpAddress']
        print(f"Public IP address: {public_ip}")
        print(f"You can now SSH into your instance using:")
        print(f"ssh -i {KEY_FILE_PATH} ec2-user@{public_ip}")
        # Note: The username might differ (e.g., ubuntu, centos, depending on the AMI)

    except Exception as e:
        print(f"An error occurred: {e}")

# --- Main script execution ---
if __name__ == "__main__":
    key_name = create_key_pair()
    if key_name:
        security_group_id = create_security_group()
        if security_group_id:
            create_ec2_instance(key_name, security_group_id)