import sys
import os
import json
import time
import config
from workflow import ClosiraWorkflow
from models import ConversationState

# ANSI color codes for premium styling
C_BLUE = "\033[94m"
C_CYAN = "\033[96m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_RED = "\033[91m"
C_MAGENTA = "\033[95m"
C_BOLD = "\033[1m"
C_UNDERLINE = "\033[4m"
C_RESET = "\033[0m"

def print_header():
    print(f"\n{C_CYAN}{C_BOLD}" + "="*70)
    print("      CLOSIRA AI CUSTOMER WORKFLOW SIMULATOR — BLOOM AESTHETICS      ")
    print("="*70 + f"{C_RESET}")
    print(f"{C_BLUE}An elegant, safety-first agentic communication pipeline.{C_RESET}")
    print(f"{C_BLUE}Configured for: {C_BOLD}Bloom Aesthetics Clinic{C_RESET}")
    print(f"Commands: {C_BOLD}/summary{C_RESET} - view current summary, {C_BOLD}/exit{C_RESET} - close session")
    print(f"{C_CYAN}" + "="*70 + f"{C_RESET}\n")

def print_summary(summary):
    print(f"\n{C_MAGENTA}{C_BOLD}" + "="*70)
    print("                   SESSION SUMMARY & OPERATIONS LOG                  ")
    print("="*70 + f"{C_RESET}")
    
    print(f"{C_BOLD}Customer Primary Intent:{C_RESET} {summary.customer_intent}")
    
    print(f"\n{C_BOLD}Lead Qualification Details Collected:{C_RESET}")
    for key, value in summary.details_collected.items():
        v_str = f"{C_GREEN}{value}{C_RESET}" if value and value != "Not provided" else f"{C_YELLOW}Not provided{C_RESET}"
        name = key.replace("_", " ").title()
        print(f"  • {name}: {v_str}")
        
    print(f"\n{C_BOLD}Clinic SOP Gaps Identified:{C_RESET}")
    if summary.sop_gaps:
        for gap in summary.sop_gaps:
            print(f"  • {C_RED}{gap}{C_RESET}")
    else:
        print(f"  • {C_GREEN}None (All queries grounded in SOP){C_RESET}")
        
    print(f"\n{C_BOLD}Recommended Next Action:{C_RESET}")
    print(f"  {C_CYAN}{summary.recommended_next_action}{C_RESET}")
    
    print(f"{C_MAGENTA}" + "="*70 + f"{C_RESET}\n")

def main():
    # Verify environment variables
    if not config.verify_config():
        sys.exit(1)
        
    print_header()
    
    print(f"{C_YELLOW}[System] Initializing safety workflow, grounding SOP, and connecting to OpenAI...{C_RESET}")
    try:
        workflow = ClosiraWorkflow()
        print(f"{C_GREEN}[System] Ready! Simulating incoming chat connection.{C_RESET}\n")
    except Exception as e:
        print(f"{C_RED}[System Error] Failed to initialize workflow: {str(e)}{C_RESET}")
        sys.exit(1)
        
    # Initial greetings
    print(f"{C_GREEN}{C_BOLD}Assistant:{C_RESET} Welcome to Bloom Aesthetics Clinic! How can I help you today?")
    
    while True:
        try:
            # User input
            user_input = input(f"\n{C_BLUE}{C_BOLD}Customer (You):{C_RESET} ").strip()
            
            if not user_input:
                continue
                
            # Handle special exit/summary commands
            if user_input.lower() in ["/exit", "exit", "quit", "/quit"]:
                print(f"\n{C_YELLOW}[System] Generating final report and ending session...{C_RESET}")
                summary = workflow.generate_session_summary()
                print_summary(summary)
                print(f"{C_GREEN}[System] Session closed successfully. Goodbye!{C_RESET}\n")
                break
                
            if user_input.lower() == "/summary":
                summary = workflow.generate_session_summary()
                print_summary(summary)
                continue
                
            # Process turn with dynamic loader
            print(f"{C_YELLOW}Processing safety audits & FAQ databases...{C_RESET}", end="\r")
            
            # Record start time for latency checking (subtle premium touch)
            start_time = time.time()
            ai_response = workflow.process_message(user_input)
            latency = time.time() - start_time
            
            # Clear processing log
            print(" " * 60, end="\r")
            
            # Display response
            print(f"{C_GREEN}{C_BOLD}Assistant:{C_RESET} {ai_response}")
            
            # State Dashboard (Subtle dashboard in the console to show Stage, variables)
            print(f"\n{C_CYAN}{'-'*30} WORKFLOW DASHBOARD {'-'*30}")
            state_color = C_GREEN
            if workflow.state == ConversationState.ESCALATED:
                state_color = C_RED
            elif workflow.state == ConversationState.LEAD_QUALIFICATION:
                state_color = C_YELLOW
                
            print(f"  {C_BOLD}Stage / State:{C_RESET} {state_color}{workflow.state.value}{C_RESET} | {C_BOLD}Turn Latency:{C_RESET} {latency:.2f}s")
            
            if workflow.state == ConversationState.FAQ:
                print(f"  {C_BOLD}Unanswered Count:{C_RESET} {C_YELLOW}{workflow.unanswered_questions_count}/2{C_RESET}")
                if workflow.sop_gaps:
                    print(f"  {C_BOLD}Active SOP Gaps:{C_RESET} {C_RED}{len(workflow.sop_gaps)}{C_RESET}")
                    
            elif workflow.state == ConversationState.LEAD_QUALIFICATION:
                print(f"  {C_BOLD}Lead Data Extracted:{C_RESET}")
                interest = f"{C_GREEN}Interested ({workflow.lead_data.treatment_interest}){C_RESET}" if workflow.lead_data.treatment_interest else f"{C_YELLOW}Missing{C_RESET}"
                prev = f"{C_GREEN}Collected{C_RESET}" if workflow.lead_data.previous_treatments else f"{C_YELLOW}Missing{C_RESET}"
                goals = f"{C_GREEN}Collected{C_RESET}" if workflow.lead_data.skin_goals else f"{C_YELLOW}Missing{C_RESET}"
                print(f"    • Treatment: {interest}")
                print(f"    • Prior Treatments: {prev}")
                print(f"    • Aesthetic Goals: {goals}")
                
            elif workflow.state == ConversationState.ESCALATED:
                print(f"  {C_BOLD}Escalation Trigger:{C_RESET} {C_RED}{workflow.escalation_trigger_type.value}{C_RESET}")
                print(f"  {C_BOLD}Audit Reason:{C_RESET} {C_RED}{workflow.escalation_reason}{C_RESET}")
                # Automatically trigger summary and exit
                print(f"\n{C_YELLOW}[System] Escalation detected. Compiling audit logs and ending session...{C_RESET}")
                summary = workflow.generate_session_summary()
                print_summary(summary)
                break
                
            elif workflow.state == ConversationState.COMPLETED:
                print(f"  {C_BOLD}Lead Status:{C_RESET} {C_GREEN}Fully Qualified (100%){C_RESET}")
                # Automatically trigger summary and exit
                print(f"\n{C_YELLOW}[System] Lead successfully qualified. Compiling details and ending session...{C_RESET}")
                summary = workflow.generate_session_summary()
                print_summary(summary)
                break
                
            print(f"{C_CYAN}{'-'*80}{C_RESET}")
            
        except KeyboardInterrupt:
            print(f"\n\n{C_YELLOW}[System] Session interrupted. Exiting...{C_RESET}")
            break
        except Exception as e:
            print(f"\n{C_RED}[System Error] Unexpected exception: {str(e)}{C_RESET}")
            break

if __name__ == "__main__":
    main()
