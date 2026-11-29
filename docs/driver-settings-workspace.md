# Configurações do entregador
- Perfil somente leitura, obtido após a autorização da empresa e da conta. Contato de empresa somente se cadastrado.
- Senha: endpoint existente /auth/account/password com CSRF, Argon2, verificação de senha atual, confirmação, limite de tentativas, versão da sessão e reautenticação. UI solicita pausar e concluir/liberar entregas antes da mudança; não guarda senhas em armazenamento web.
- Navegação preferencial neste navegador/conta: Google Maps, Waze, Apple Maps. Waze usa busca para endereços sem coordenada confirmada. Não transmite endereço até o clique de navegação.
- Diagnóstico sem coleta adicional, sem posição exposta e sem botão independente de parar GPS. Instalação PWA depende do navegador e não garante GPS em segundo plano.
- Pix: geometria vetorial obtida de https://github.com/simple-icons/simple-icons/blob/develop/icons/pix.svg, com a cor da interface. Diretrizes: https://www.bcb.gov.br/content/estabilidadefinanceira/pix/Regulamento_Pix/I_manual_uso_marca_pix.pdf
- Referências: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html ; https://developers.google.com/waze/deeplinks ; https://entregador.ifood.com.br/ajuda/cadastro/
