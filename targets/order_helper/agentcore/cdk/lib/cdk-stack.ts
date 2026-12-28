import { AgentCoreApplication, type AgentCoreApplicationProps } from '@aws/agentcore-cdk';
import { RemovalPolicy, Stack, type StackProps } from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import { Construct } from 'constructs';

export interface AgentCoreStackProps extends StackProps {
  /** Props for the AgentCore application, produced by transformAgentCoreJson from agentcore/agentcore.json. */
  application: AgentCoreApplicationProps;
}

/**
 * The stack the AgentCore CLI deploys. Everything declared in agentcore/agentcore.json is
 * created by the AgentCoreApplication construct. Add your own resources below it and wire
 * them to your runtimes and harnesses through the application's accessors.
 */
export class AgentCoreStack extends Stack {
  public readonly application: AgentCoreApplication;

  constructor(scope: Construct, id: string, props: AgentCoreStackProps) {
    super(scope, id, props);
    this.application = new AgentCoreApplication(this, 'Application', props.application);

    // Quality Gate chaos lock 2 (ADR-012): the signing key for chaos stamps.
    // Created and deleted together with the order helper. Only this runtime (and qg-runner) may read it.
    const chaosKey = new secretsmanager.Secret(this, 'QgChaosSigningKey', {
      secretName: 'qg/chaos-signing-key',
      description: 'Quality Gate chaos stamp signing key (test deployments only)',
      generateSecretString: { passwordLength: 48, excludePunctuation: true },
      removalPolicy: RemovalPolicy.DESTROY,
    });
    this.application.runtime('order_helper').grantRead(chaosKey);

    // Well-Architected review 2026-12-28 (Security): the order helper may only use Claude Haiku 4.5.
    // The construct grants bedrock:InvokeModel on every inference profile; this Deny blocks all other models.
    const haikuProfile = 'us.anthropic.claude-haiku-4-5-20251001-v1:0';
    const haikuModel = 'anthropic.claude-haiku-4-5-20251001-v1:0';
    this.application.runtime('order_helper').addToRolePolicy(new iam.PolicyStatement({
      sid: 'OnlyClaudeHaiku',
      effect: iam.Effect.DENY,
      actions: ['bedrock:InvokeModel', 'bedrock:InvokeModelWithResponseStream'],
      notResources: [
        `arn:aws:bedrock:*:${this.account}:inference-profile/${haikuProfile}`,
        `arn:aws:bedrock:*::foundation-model/${haikuModel}`,
      ],
    }));

    // Example: give a runtime a DynamoDB table.
    //
    // import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
    // const orders = new dynamodb.Table(this, 'Orders', {
    //   partitionKey: { name: 'pk', type: dynamodb.AttributeType.STRING },
    // });
    // const checkout = this.application.runtime('checkout'); // or .harness('support')
    // checkout.grantReadWrite(orders);
    // checkout.addEnvironmentVariable('ORDERS_TABLE', orders.tableName);
  }
}
