from constructs import Construct
import json
from aws_cdk import (
    Stack,
    aws_ec2 as _ec2,
    aws_ecs as _ecs,
    aws_iam as _iam,
    aws_ssm as _ssm,
    aws_events_targets as _targets,
    aws_events as _events,
    aws_logs as _logs,
    aws_elasticloadbalancingv2 as _elbv2,
    aws_servicediscovery as _servicediscovery,
    Duration,
    CfnOutput,
    RemovalPolicy,
)

class fastapi_stack(Stack):  # Renamed to reflect this is for FastAPI

    def __init__(self, 
                 scope: Construct, 
                 construct_id: str,
                 project_name: str,
                 stage: str,
                 **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        env_account = Stack.of(self).account
        env_region = Stack.of(self).region
        type = 'website'

        # -------------------------------------------------------------
        # SSM Parameters
        # -------------------------------------------------------------

        kitsa_pre_cicd_infra_vpc = _ec2.Vpc.from_lookup(
            self,
            f"{project_name}-msf-fastapi-stack-vpc-{stage}",
            vpc_id = _ssm.StringParameter.value_from_lookup(self, f'/{project_name}/{stage}/cdk/kitsa_pre_cicd_infra/vpc_id'))

        # Create security group for FastAPI service
        fastapi_security_group = _ec2.SecurityGroup(
            self,
            f"{project_name}-fastapi-sg-{stage}",
            vpc=kitsa_pre_cicd_infra_vpc,
            description=f"Security group for FastAPI service {stage}",
            allow_all_outbound=True
        )
        
        # Allow inbound traffic on port 8000 (standard FastAPI port)
        fastapi_security_group.add_ingress_rule(
            peer=_ec2.Peer.any_ipv4(),
            connection=_ec2.Port.tcp(8000),
            description="Allow inbound traffic to FastAPI"
        )

        # -------------------------------------------------------------
        # ECS Cluster, Task Definition, Container
        # -------------------------------------------------------------

        # Create new ECS cluster
        fastapi_ecs_cluster = _ecs.Cluster(
            self,
            f"{project_name}-msf-fastapi-ecs-cluster-{stage}",
            cluster_name = f"{project_name}-msf-fastapi-ecs-cluster-{stage}",
            vpc = kitsa_pre_cicd_infra_vpc
        )

        # Create new task definition
        fastapi_fargate_task = _ecs.FargateTaskDefinition(
            self,
            f"{project_name}-msf-fastapi-task-definition-{stage}",
            family = f"{project_name}-msf-fastapi-task-definition-{stage}",
            memory_limit_mib = 4096,  # 4GB - typically enough for FastAPI
            cpu = 1024,  # 1 vCPU - adjust based on your workload
            runtime_platform={
                "cpu_architecture": _ecs.CpuArchitecture.X86_64,
                "operating_system_family": _ecs.OperatingSystemFamily.LINUX
            }
        )
        
        # Define the IAM policy statement for ssm:GetParameter
        policy_ssm_parameter_access = _iam.PolicyStatement(
            actions = ["ssm:GetParameter"],
            effect = _iam.Effect.ALLOW,
            resources = ["arn:aws:ssm:"+env_region+":"+env_account+":parameter/*"]
        )

        policy_secret_access = _iam.PolicyStatement(
            actions = [
                "secretsmanager:DescribeSecret",
                "secretsmanager:GetSecretValue"
            ],
            effect = _iam.Effect.ALLOW,
            resources = ["arn:aws:secretsmanager:"+env_region+":"+env_account+":secret:*"]
        )

        # Attach the IAM policy to the IAM role associated with the Fargate task
        fastapi_fargate_task.add_to_task_role_policy(policy_ssm_parameter_access)
        fastapi_fargate_task.add_to_task_role_policy(policy_secret_access)

        # Create a log group with removal policy to avoid issues on cleanup
        fastapi_fargate_log_group = _logs.LogGroup(
            self,
            f"{project_name}-msf-fastapi-log-group-{stage}",
            log_group_name = f"{project_name}-msf-fastapi-log-group-{stage}",
            retention = _logs.RetentionDays.ONE_WEEK,
            removal_policy = RemovalPolicy.DESTROY  # Clean up log group when stack is destroyed
        )

        # Add container to the fargate task - FastAPI specific configuration
        container = fastapi_fargate_task.add_container(
            f"{project_name}-msf-fastapi-container-{stage}",
            container_name = f"{project_name}-msf-fastapi-container-{stage}",
            image = _ecs.ContainerImage.from_asset(
                directory = './',
                file = 'cdk_stacks/ecs/Dockerfile.fastapi'  # Update path to your FastAPI Dockerfile
            ),
            command = [
                "uvicorn", 
                "main:app", 
                "--host", "0.0.0.0", 
                "--port", "8000"
            ],  # Standard FastAPI run command with uvicorn
            environment = { 
                "ENVIRONMENT": stage,
                "PROJECT_NAME": project_name,
                "REGION": env_region,
                # Add other environment variables your FastAPI app needs
                "LOG_LEVEL": "info",
                "WORKERS": "4"  # Number of worker processes for async handling
            },
            port_mappings = [
                _ecs.PortMapping(
                    container_port=8000,  # FastAPI typically runs on 8000
                    host_port=8000,
                    protocol=_ecs.Protocol.TCP
                )
            ],                                
            logging = _ecs.LogDriver.aws_logs(
                stream_prefix = project_name + '-fastapi-ecs-logs-' + stage, 
                log_group = fastapi_fargate_log_group
            )
        )

        # In your FastAPI ECS service stack
        fastapi_service = _ecs.FargateService(
            self,
            f"{project_name}-fastapi-service-{type}-{stage}",
            cluster=fastapi_ecs_cluster,
            task_definition=fastapi_fargate_task,
            security_groups=[fastapi_security_group],
            desired_count=2,
            service_name=f"{project_name}-fastapi-{type}-{stage}",
            vpc_subnets=_ec2.SubnetSelection(subnet_type=_ec2.SubnetType.PRIVATE_WITH_NAT),
            assign_public_ip=False,
            # Connect to the Service Discovery service
            cloud_map_options=_ecs.CloudMapOptions(
                cloud_map_namespace=_servicediscovery.PrivateDnsNamespace.from_private_dns_namespace_attributes(
                    self,
                    f"{project_name}-import-namespace-{type}-{stage}",
                    namespace_id=_ssm.StringParameter.from_string_parameter_attributes(
                        self,
                        f"{project_name}-import-namespace-id-{type}-{stage}",
                        parameter_name=f"/{project_name}/{stage}/{type}/service_discovery/namespace_id"
                    ).string_value,
                    namespace_name=_ssm.StringParameter.from_string_parameter_attributes(
                        self,
                        f"{project_name}-import-namespace-name-{type}-{stage}",
                        parameter_name=f"/{project_name}/{stage}/{type}/service_discovery/namespace_name"
                    ).string_value,
                    namespace_arn="arn:aws:servicediscovery:" + env_region + ":" + env_account + ":namespace/" + _ssm.StringParameter.from_string_parameter_attributes(
                        self,
                        f"{project_name}-import-namespace-id2-{type}-{stage}",
                        parameter_name=f"/{project_name}/{stage}/{type}/service_discovery/namespace_id"
                    ).string_value
                ),
                service=_servicediscovery.Service.from_service_attributes(
                    self,
                    f"{project_name}-import-service-{type}-{stage}",
                    service_id=_ssm.StringParameter.from_string_parameter_attributes(
                        self,
                        f"{project_name}-import-service-id-{type}-{stage}",
                        parameter_name=f"/{project_name}/{stage}/{type}/service_discovery/fastapi_service_id"
                    ).string_value,
                    service_arn=_ssm.StringParameter.from_string_parameter_attributes(
                        self,
                        f"{project_name}-import-service-arn-{type}-{stage}",
                        parameter_name=f"/{project_name}/{stage}/{type}/service_discovery/fastapi_service_arn"
                    ).string_value
                ),
                container_port=8000,  # Updated port to match FastAPI port
                dns_record_type=_servicediscovery.DnsRecordType.A,
                dns_ttl=Duration.seconds(10)
            )
        )
        
        # Auto-scaling for FastAPI service
        scaling = fastapi_service.auto_scale_task_count(
            max_capacity=10,
            min_capacity=2
        )
        
        scaling.scale_on_cpu_utilization(
            f"{project_name}-fastapi-cpu-scaling-{stage}",
            target_utilization_percent=70,
            scale_in_cooldown=Duration.seconds(300),
            scale_out_cooldown=Duration.seconds(60)
        )