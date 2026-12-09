# Continuidade das respostas de assinatura

O fluxo qualificado inclui confirmação, POST externo, mensagem com dados de acesso e botão de suporte. A imagem publicada é identificada por digest e só é publicada depois dos testes da imagem final, sem rede e com transporte simulado.

## Recuperação automática limitada

Enquanto a admissão original estiver vigente, o polling de cinco segundos pode retomar um descritor já conhecido que ainda não tenha reserva de envio. Pode também persistir novamente um resultado HTTP já recebido. Essa persistência não repete o POST externo.

A prova conserva contato, dispositivo, geração e revisão originais. A autorização SQL e a política atual são conferidas antes de qualquer efeito externo. A prova expira em dez minutos, sem renovação pelos sucessores, permitindo os 300 segundos de atraso configurável mais o tempo de transporte.

Reservas com resultado incerto, respostas aceitas, contatos afetados pelo áudio retido e efeitos antigos do outbox global continuam protegidos. Um reinício não transforma uma tentativa incerta em um novo envio. O volume da sessão e o histórico não podem ser limpos para destravar a fila.

## Diagnóstico

Os registros do serviço usam `component=orion-chatbot-queue`:

- `admission_stalled`: a etapa ficou pelo menos 60 segundos além do seu horário devido, aguardando autorização ou persistência de resultado.
- `admission_recovered`: uma etapa anteriormente travada foi aceita.
- `admission_expired`: a prova expirou ou a configuração original foi revogada.
- `recovery_unavailable`: a evidência local de envio não pôde ser lida; a recuperação não executa o efeito.

Os eventos incluem identificadores técnicos e tipo de ação. Não incluem telefone, texto da mensagem, credenciais, URL externa nem detalhes do provedor. Um WhatsApp conectado, isoladamente, não confirma a conclusão de uma sequência.

## Antes de outra publicação

Execute a qualificação de `.github/workflows/baltigoflix-sequences.yml`. Ela exige os testes de sequência, POST único, recibo perdido, revogação, destinatário incorreto, recuperação anterior à autorização, espera máxima e reinício sem duplicação. Testes cancelados ou ignorados impedem a publicação. O resultado TAP e o digest qualificado ficam nos artefatos do GitHub Actions.

Depois da publicação, confirme o digest da origem no Railway, o sucesso da implantação e a conexão do canal da empresa. Não envie mensagens a clientes como teste nem reenvie histórico sem instrução explícita. Para reverter esta etapa, a imagem anterior qualificada é `ghcr.io/qgbaltigo/orion-assistente-qr-bridge@sha256:fcd7902be4bdbe387f72b76714a8528d7a27d30e5f590a03cbabbbb743907995`.
