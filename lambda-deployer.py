# deploy_lambda.py

import boto3
import json
import os
import zipfile
from botocore.exceptions import ClientError
from io import BytesIO
import time 

# --- Configurações da Função Lambda ---
FUNCTION_NAME = "ec2CreatorFunction"
RUNTIME = "python3.12"
HANDLER = "ec2_creator.lambda_handler"
LAMBDA_CODE_FILE = "ec2_creator.py"
REGION = "us-east-1"

# --- Variáveis de Ambiente para a Função Lambda ---
ENVIRONMENT_VARS = {
    'AMI': 'ami-00ca32bbc84273381', 
    'INSTANCE_TYPE': 't2.micro',
    'KEY_NAME': 'ec2-python-keypair',
    'SUBNET_ID': 'subnet-00f3e32279a14768e' 
}

# --- Clientes Boto3 ---
iam_client = boto3.client('iam', region_name=REGION)
lambda_client = boto3.client('lambda', region_name=REGION)

def create_lambda_role():
    """Cria uma role IAM com permissões de execução do Lambda e criação de EC2."""
    role_name = f"{FUNCTION_NAME}-role"
    assume_role_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole"
            }
        ]
    }
    
    try:
        print(f"Criando role IAM: {role_name}...")
        create_role_response = iam_client.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=json.dumps(assume_role_policy)
        )
        role_arn = create_role_response['Role']['Arn']
        
        # Anexar a política de permissões de EC2 (política inline)
        iam_client.put_role_policy(
            RoleName=role_name,
            PolicyName="ec2-run-instances-policy",
            PolicyDocument=json.dumps({
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "ec2:RunInstances",
                            "ec2:DescribeInstances",
                            "ec2:CreateTags"
                        ],
                        "Resource": "*"
                    }
                ]
            })
        )
        
        # Anexar a política gerenciada para logs do CloudWatch
        log_policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
        print("Anexando a política de logs do CloudWatch...")
        iam_client.attach_role_policy(
            RoleName=role_name,
            PolicyArn=log_policy_arn
        )

        # --- SOLUÇÃO PARA O ERRO ---
        # Atraso após TODAS as mudanças no IAM para garantir a propagação completa
        print("Aguardando 20 segundos para a propagação completa das políticas IAM...")
        time.sleep(20)
        # --- FIM DA SOLUÇÃO ---
        
        return role_arn
        
    except ClientError as e:
        if e.response['Error']['Code'] == 'EntityAlreadyExists':
            print(f"Role '{role_name}' já existe. Usando a role existente.")
            role_arn = iam_client.get_role(RoleName=role_name)['Role']['Arn']
            # Atenção: Se a role já existe, as permissões podem já ter sido propagadas.
            # No entanto, se você estiver executando o script pela primeira vez
            # com as novas permissões, um pequeno delay pode ser necessário.
            return role_arn
        else:
            raise

def create_zip_package():
    """Compacta o código Python em um arquivo .zip em memória."""
    print("Empacotando o código Lambda...")
    in_memory_zip = BytesIO()
    with zipfile.ZipFile(in_memory_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.write(LAMBDA_CODE_FILE, os.path.basename(LAMBDA_CODE_FILE))
    in_memory_zip.seek(0)
    print("Pacote .zip criado com sucesso.")
    return in_memory_zip.read()

def deploy_lambda_function(role_arn, zip_package):
    """Cria ou atualiza a função Lambda."""
    try:
        print(f"Criando a função Lambda '{FUNCTION_NAME}'...")
        response = lambda_client.create_function(
            FunctionName=FUNCTION_NAME,
            Runtime=RUNTIME,
            Role=role_arn,
            Handler=HANDLER,
            Code={'ZipFile': zip_package},
            Environment={'Variables': ENVIRONMENT_VARS}
        )
        print("Função Lambda criada com sucesso!")
        return response
    except ClientError as e:
        if e.response['Error']['Code'] == 'ResourceConflictException':
            print(f"Função Lambda '{FUNCTION_NAME}' já existe. Atualizando...")
            response = lambda_client.update_function_code(
                FunctionName=FUNCTION_NAME,
                ZipFile=zip_package
            )
            print("Função Lambda atualizada com sucesso!")
            return response
        else:
            raise

if __name__ == "__main__":
    try:
        lambda_role_arn = create_lambda_role()
        lambda_zip_package = create_zip_package()
        if lambda_role_arn and lambda_zip_package:
            deploy_lambda_function(lambda_role_arn, lambda_zip_package)
            print("\nExecução finalizada com sucesso.")

    except Exception as e:
        print(f"\nOcorreu um erro durante a implantação: {e}")